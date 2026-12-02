"""Read-only ceremony report; rankings and prediction accuracy are separate."""
from collections import Counter, defaultdict
from fractions import Fraction
import re
from statistics import mean, pstdev

from django.db.models import F
from django.utils import timezone

from .circuits import resolve_circuit
from .identity import display_name
from .league_standings import standings
from .models import DRIVER_CHOICES, DriverProfile, Event, LeagueDayDecision, LeagueSeason, PlayerWildcard, Prediction
from .score_details import CATEGORIES, explain


YEAR = 2026
WEIGHTS = dict(zip((row[0] for row in CATEGORIES), (10, 6, 4, 4, 3, 3, 5, 5, 3, 5)))
LABELS = {field: label for field, _, label in CATEGORIES} | {
    "crazy": "Crazy Prediction", "wildcard": "Личная карта этапа",
}
FERRARI_FIELDS = {"p1", "p2", "p3", "pole", "fastest_lap", "driver_of_day",
                  "sprint_winner", "sprint_qualifying_winner"}


def pct(n, d):
    return round(100 * n / d, 2) if d else None


def norm(value):
    return str(value).strip().casefold() if value is not None else ""


def test_account(user):
    # Match the explicit test prefix convention, not arbitrary substrings.
    return user.is_staff or any(re.match(r"^(?:test|тест|demo)(?:[\W_0-9]|$)", name, re.I)
                                for name in (user.username, display_name(user)))


def answer_rows(score, prediction, result, event, card, legacy_day=None):
    rows, _ = explain(score, prediction, result, event)
    snapshot = getattr(score, "input_data", {}) or {}
    local = snapshot.get("local", {})
    base = score.breakdown.get("base", score.breakdown)
    podium = local.get("podium")
    if podium:
        # New league snapshots store the original podium plus the actually used edit.
        from types import SimpleNamespace
        from .prediction_rules import calculate_base_points
        effective = {row["field"]: row["prediction_raw"] for row in rows}
        effective[podium["slot"]] = podium["driver"]
        defaults = dict.fromkeys(WEIGHTS, "")
        actual = defaults | {f: getattr(result, f, "") for f in WEIGHTS} | snapshot.get("result", {})
        _, effective_points = calculate_base_points(SimpleNamespace(**(defaults | effective)),
            SimpleNamespace(**actual, event=event))
    for row in rows:
        field, picked, fact = row["field"], row["prediction_raw"], row["actual_raw"]
        points = row["points"]
        if podium and field == podium["slot"]:
            picked = podium["driver"]
            points = effective_points.get(field.upper(), 0) + effective_points.get(field.upper() + " (Top-3)", 0)
        if field == "driver_of_day" and local.get("driver_of_day"):
            fact = local["driver_of_day"]["drivers"]
            points += local["driver_of_day"]["delta"]
        elif field == "driver_of_day" and legacy_day is not None:
            fact = legacy_day
        if norm(picked) == "":
            continue
        if isinstance(fact, list) and not any(map(norm, fact)):
            continue
        if fact is None or fact == "":
            continue
        hit = norm(picked) in {norm(value) for value in fact} if isinstance(fact, list) else norm(picked) == norm(fact)
        yield field, norm(picked), hit, points, WEIGHTS[field]
    text = (getattr(prediction, "crazy_prediction", "") or "").strip()
    if text:
        points = getattr(score, "crazy_points", base.get("Crazy Prediction", 0))
        yield "crazy", text, points > 0, points, 5
    if card and card.answered_at and card.answered_at < event.deadline and card.selected_option and card.question.correct_option:
        if "Личная карта этапа" in base:
            yield "wildcard", card.selected_answer, card.is_correct, base["Личная карта этапа"], card.question.points


def main_season():
    seasons = LeagueSeason.objects.filter(season__year=YEAR, league__archived_at__isnull=True).select_related(
        "league", "season", "start_event")
    season = seasons.filter(league__legacy_key="original-friends").first()
    if not season:
        matches = list(seasons.filter(league__name__istartswith="Fastlap Main")[:2])
        season = matches[0] if len(matches) == 1 else None
    return season


def collect(include_finale=False):
    now = timezone.now()
    season = main_season()
    if not season:
        return build_report([], {}, set(), include_finale, "", ["Не найден однозначный сезон Fastlap Main 2026."])
    data = standings(season)
    users = {entry.membership.user_id: display_name(entry.membership.user) for entry in data["entries"]
             if not test_account(entry.membership.user)}
    eligible = {entry.membership.user_id: entry.first_event.round_number for entry in data["entries"]
                if entry.membership.user_id in users}
    circuits = {e.pk: resolve_circuit(e.circuit, e.name, YEAR) or {} for e in data["events"]}
    finale = min((e.round_number for e in data["events"] if circuits[e.pk].get("key") == "yas-marina"), default=None)
    # Missing circuit metadata must not silently include a finale under a different name.
    events = Event.objects.filter(pk__in=circuits, status=Event.Status.SCORED, deadline__lte=now,
        result__isnull=False).select_related("result").order_by("round_number")
    if not include_finale and finale is not None:
        events = events.filter(round_number__lt=finale)
    events = [e for e in events if (not e.race_datetime or e.race_datetime <= now)
              and (not e.result.published_at or e.result.published_at <= now)]
    ids = [e.pk for e in events]
    predictions = {(p.user_id, p.event_id): p for p in Prediction.objects.filter(
        event_id__in=ids, user_id__in=users, created_at__lt=F("event__deadline"))}
    cards = {(c.user_id, c.event_id): c for c in PlayerWildcard.objects.filter(
        event_id__in=ids, user_id__in=users).select_related("question")} if season.is_legacy else {}
    local_days = dict(LeagueDayDecision.objects.filter(league_season=season, event_id__in=ids)
                      .values_list("event_id", "drivers")) if season.is_legacy else {}
    ferrari = set(DriverProfile.objects.filter(season_year=YEAR, team__iexact="Ferrari").values_list("key", flat=True))
    ferrari.update(key for key, label in DRIVER_CHOICES if label.endswith("(Ferrari)"))
    report_events = []
    warnings = []
    missing = 0
    if not include_finale and finale is None:
        warnings.append("Карточка Абу-Даби не найдена; использованы только уже рассчитанные этапы.")
    for event in events:
        drivers = {}
        result_known = bool(event.result.p1)
        for uid in users:
            score = data["scores_map"].get((uid, event.pk))
            if not score or eligible[uid] > event.round_number:
                continue
            pred = predictions.get((uid, event.pk))
            snapshot = getattr(score, "input_data", {}).get("prediction")
            if pred is None and not snapshot:
                missing += 1
                continue
            drivers[uid] = (score.points, list(answer_rows(
                score, pred, event.result, event, cards.get((uid, event.pk)), local_days.get(event.pk))))
        if drivers:
            report_events.append((event.round_number, circuits[event.pk].get("grand_prix", event.name), drivers,
                                  norm(event.result.p1) in ferrari if result_known else None))
    if missing:
        warnings.append(f"Исключено строк зачёта без прогноза до дедлайна и без снимка: {missing}.")
    if season.is_legacy:
        warnings.append("Исторические результаты без снимка сверяются с текущей карточкой этапа. Для старых Safety Car/DNF нулевое значение неотличимо от ручного нуля; нули в сохранённых прогнозах считаются ответами.")
    return build_report(report_events, users, ferrari, include_finale, season.league.name, warnings)


def extreme(rows, field, *, smallest=False):
    rows = [r for r in rows if r[field] is not None]
    if not rows:
        return []
    value = (min if smallest else max)(r[field] for r in rows)
    return [r for r in rows if r[field] == value]


def describe_count(rows):
    n = len(rows)
    hit = sum(r[2] for r in rows)
    return dict(count=n, correct=hit, incorrect=n-hit, percent=pct(hit, n), points=sum(r[3] for r in rows))


def build_report(events, users, ferrari, include_finale, league, warnings):
    answers, ranks, event_stats, gaps, records, moves, gains = [], [], [], [], [], [], []
    leaders = Counter()
    winners = Counter()
    streaks, maxima = defaultdict(Counter), defaultdict(Counter)
    totals = Counter()
    previous, previous_rank, changes, previous_round = set(), {}, 0, None
    categories, player_rows, picks = defaultdict(list), defaultdict(list), defaultdict(list)
    if not events:
        warnings.append("Нет подходящих рассчитанных этапов. Нулевые объёмы означают пустую выборку, а не результаты сезона.")
    for rnd, event, players, ferrari_won in events:
        if previous_round is not None and rnd != previous_round + 1:
            streaks.clear()
        previous_round = rnd
        points = {u: row[0] for u, row in players.items()}
        order = sorted(points, key=lambda u: (-points[u], users[u].casefold(), u))
        scores = sorted(set(points.values()), reverse=True)
        first = [u for u in order if points[u] == scores[0]]
        second = [u for u in order if len(scores) > 1 and points[u] == scores[1]]
        if len(order) > 1:
            gaps.append(dict(event=event, leaders=[users[u] for u in first], runners_up=[users[u] for u in second] if len(first) == 1 else [users[u] for u in first],
                             gap=0 if len(first) > 1 else scores[0]-scores[1]))
        winners.update(first)
        totals.update(points)
        top = max(totals.values())
        current = {u for u in totals if totals[u] == top}
        changes += bool(previous and previous != current)
        previous = current
        leaders.update(current)
        current_rank = {u: 1 + sum(value > total for value in totals.values()) for u, total in totals.items()}
        previous_top = max((v[1] for v in previous_rank.values()), default=0)
        for u, (before_rank, before_points) in previous_rank.items():
            pos = before_rank-current_rank[u]
            if pos > 0:
                moves.append(dict(player=users[u], event=event, before=before_rank, after=current_rank[u], positions=pos))
            before_gap, after_gap = previous_top-before_points, top-totals[u]
            if before_gap > after_gap:
                gains.append(dict(player=users[u], event=event, before=before_gap, after=after_gap, gap=before_gap-after_gap))
        previous_rank = {u: (current_rank[u], totals[u]) for u in totals}
        accuracy, event_answers = [], []
        for u in users:
            items = players.get(u, (None, []))[1]
            by_field = {a[0]: a for a in items}
            placing = 1 + sum(v > points[u] for v in points.values()) if u in players else None
            conditions = dict(wins=u in first, top3=placing is not None and placing <= 3,
                no_wins=placing is not None and u not in first,
                wrong_p1="p1" in by_field and not by_field["p1"][2],
                ferrari_drought=ferrari_won is False and "p1" in by_field and by_field["p1"][1] in ferrari)
            for key, yes in conditions.items():
                streaks[u][key] = streaks[u][key]+1 if yes else 0
                maxima[u][key] = max(maxima[u][key], streaks[u][key])
            if placing is None:
                continue
            ranks.append((u, placing))
            records.append(dict(player=users[u], event=event, points=points[u], correct=sum(a[2] for a in items)))
            ceiling = sum(a[4] for a in items)
            if ceiling:
                accuracy.append(Fraction(sum(a[3] for a in items), ceiling))
            for a in items:
                categories[a[0]].append(a)
                player_rows[u].append(a)
                if a[0] not in {"crazy", "wildcard"}:
                    picks[(rnd, event, a[0], a[1])].append((users[u], a[2]))
            event_answers.extend(items)
        answers.extend(event_answers)
        event_stats.append(dict(event=event, round=rnd, points=sum(points.values()),
            accuracy=round(float(mean(accuracy))*100, 2) if accuracy else None,
            _accuracy=mean(accuracy) if accuracy else None, incorrect=sum(not a[2] for a in event_answers)))

    participants = list(totals)
    def personal(fn, field="count"):
        return [dict(player=users[u], **{field: fn(u)}) for u in participants]
    def most(fn, field="count"):
        return extreme([r for r in personal(fn, field) if r[field]], field)
    def streak(key):
        return most(lambda u: maxima[u][key])
    def one_event(field, smallest=False):
        return [{k: v for k, v in r.items() if not k.startswith("_")} for r in extreme(event_stats, field, smallest=smallest)]

    crazy_rows = []
    for _, event, players, _ in events:
        for u, (_, items) in players.items():
            crazy_rows.extend(dict(player=users[u], event=event, text=a[1], points=a[3])
                              for a in items if a[0] == "crazy" and a[2])
    # Prefer substantive stories, and pick a representative from each author
    # before giving one author a second slot in the shortlist.
    by_length = sorted(crazy_rows, key=lambda row: -len(row["text"]))
    representatives = {}
    for row in by_length:
        representatives.setdefault(row["player"], row)
    crazy_examples = [*representatives.values(), *(row for row in by_length if representatives[row["player"]] is not row)][:12]
    crazy_players = [dict(player=users[u], **describe_count([a for a in player_rows[u] if a[0] == "crazy"])) for u in participants]
    crazy_players = [r for r in crazy_players if r["count"]]
    ferrari_by_player = {u: [a for a in player_rows[u] if a[0] in FERRARI_FIELDS and a[1] in ferrari] for u in participants}
    ferrari_all = [a for items in ferrari_by_player.values() for a in items]
    ferrari_table = []
    for u, items in ferrari_by_player.items():
        opportunities = sum(a[0] in FERRARI_FIELDS for a in player_rows[u])
        ferrari_table.append(dict(player=users[u], wins=sum(a[0]=="p1" for a in items), poles=sum(a[0]=="pole" for a in items),
            podium=sum(a[0] in {"p1","p2","p3"} for a in items), **describe_count(items),
            opportunities=opportunities, share=pct(len(items), opportunities)))
    names = dict(DRIVER_CHOICES)
    exact_pick, single_category, miss_pick = [], Counter(), defaultdict(list)
    for (rnd, event, field, value), group in picks.items():
        hits = [name for name, hit in group if hit]
        bad = [name for name, hit in group if not hit]
        if hits:
            exact_pick.append(dict(event=event, category=LABELS[field], answer=names.get(value, value), count=len(hits), players=hits))
        if bad:
            single_category[(rnd,event,field)] += len(bad)
            miss_pick[(field,value)].extend([event]*len(bad))
    stable = []
    for u in participants:
        places = [place for uid, place in ranks if uid == u]
        if len(places) >= 2:
            stable.append(dict(player=users[u], count=len(places), mean_place=round(mean(places), 2),
                               deviation=pstdev(places)))
    for r in stable:
        r["deviation"] = round(r["deviation"], 4)
    category_table = [dict(category=label, **describe_count(categories[field])) for field, label in LABELS.items()]
    usable = [r for r in category_table if r["count"]]
    totals_answers = describe_count(answers)
    maximum = sum(a[4] for a in answers)
    won = describe_count([a for a in ferrari_all if a[0] == "p1"])
    poles = describe_count([a for a in ferrari_all if a[0] == "pole"])
    podium = describe_count([a for a in ferrari_all if a[0] in {"p1","p2","p3"}])
    def podium_count(u):
        return sum(all(any(a[0] == key and a[2] for a in players[u][1]) for key in ("p1","p2","p3"))
                   for _, _, players, _ in events if u in players)
    def add_section(key, title, items):
        return dict(id=key, title=title, metrics=[dict(id=k,title=t,value=v) for k,t,v in items])
    sections = [
        add_section("overview","Общая статистика",[
            ("completed","Завершённые этапы",len(events)), ("participants","Участники с зачётным результатом",len(participants)),
            ("predictions","Отдельные прогнозы",totals_answers["count"]), ("correct","Точные прогнозы",totals_answers["correct"]),
            ("accuracy","Доля точных прогнозов, %",totals_answers["percent"]), ("points","Очки в таблице этапов",sum(totals.values())),
            ("prediction_points","Очки за сами прогнозы",totals_answers["points"]), ("maximum","Максимум за сделанные прогнозы",maximum),
            ("realized","Реализовано от максимума, %",pct(totals_answers["points"], maximum))]),
        add_section("battle","Борьба в чемпионате",[
            ("leader_changes","Смены состава лидеров",changes), ("rounds_leading","Этапы на первом месте общего зачёта",personal(lambda u: leaders[u])),
            ("unique_winners","Разные победители этапов",len(winners)), ("wins","Победы на этапах",personal(lambda u: winners[u])),
            ("min_gap","Минимальный разрыв P1–P2",extreme(gaps,"gap",smallest=True)), ("max_gap","Максимальный разрыв P1–P2",extreme(gaps,"gap")),
            ("record","Абсолютный рекорд очков за этап",extreme(records,"points"))]),
        add_section("events","Самые запоминающиеся этапы",[
            ("unpredictable","Самый непредсказуемый Гран-при",one_event("_accuracy",True)), ("predictable","Самый предсказуемый Гран-при",one_event("_accuracy")),
            ("most_points","Больше всего очков",one_event("points")), ("least_points","Меньше всего очков",one_event("points",True)),
            ("most_wrong","Больше всего неправильных прогнозов",one_event("incorrect"))]),
        add_section("crazy","Crazy Predictions",[
            ("totals","Сделано, засчитано, доля и очки",describe_count(categories["crazy"])), ("most_hits","Больше всего засчитанных",extreme([r for r in crazy_players if r["correct"]],"correct")),
            ("best_share","Лучшая доля засчитанных",extreme(crazy_players,"percent")), ("examples","Засчитанные прогнозы — подборка для церемонии",crazy_examples),
            ("all_credited","Все засчитанные прогнозы",crazy_rows)]),
        add_section("ferrari","Вера в Ferrari",[
            ("wins","Победы Ferrari: сделано / сбылось / %",won), ("poles","Поулы Ferrari",poles), ("podium","Подиум Ferrari: отдельные позиции P1–P3",podium),
            ("positive","Все позитивные прогнозы Ferrari",describe_count(ferrari_all)), ("most_positive","Больше всего позитивных прогнозов",extreme([r for r in ferrari_table if r["count"]],"count")),
            ("most_wins","Чаще всех ставил на победу Ferrari",extreme([r for r in ferrari_table if r["wins"]],"wins")),
            ("best_share","Наибольшая доля Ferrari в соответствующих категориях",extreme([r for r in ferrari_table if r["count"]],"share")),
            ("drought","Самая длинная серия ставок на победу Ferrari без её побед",streak("ferrari_drought")),
            ("players","Сводка по игрокам: прогнозы, точность и очки",ferrari_table)]),
        add_section("records","Рекорды и камбэки",[
            ("positions","Максимум отыгранных позиций",extreme(moves,"positions")), ("gap","Максимум отыгранных очков от лидера",extreme(gains,"gap")),
            ("wins","Серия побед",streak("wins")), ("top3","Серия попаданий в топ-3",streak("top3")), ("without_win","Серия этапов без побед",streak("no_wins")),
            ("consistency","Самый стабильный игрок по месту (от двух этапов)",extreme(stable,"deviation",smallest=True)),
            ("most_correct","Максимум точных прогнозов за этап",extreme(records,"correct"))]),
        add_section("categories","Результативность по категориям",[
            ("winners","Угаданные победители гонок",sum(a[2] for a in categories["p1"])), ("poles","Угаданные поулы",sum(a[2] for a in categories["pole"])),
            ("podiums","Полностью угаданные подиумы",sum(map(podium_count,participants))),
            ("podium_positions","Точные отдельные позиции подиума",sum(a[2] for f in ("p1","p2","p3") for a in categories[f])),
            ("winner_player","Чаще всех угадывал победителя",most(lambda u: sum(a[0]=="p1" and a[2] for a in player_rows[u]))),
            ("pole_player","Чаще всех угадывал поул",most(lambda u: sum(a[0]=="pole" and a[2] for a in player_rows[u]))),
            ("podium_player","Чаще всех угадывал весь подиум",most(podium_count)), ("easiest","Самая успешная категория",extreme(usable,"percent")),
            ("hardest","Самая сложная категория",extreme(usable,"percent",smallest=True)), ("table","Все категории",category_table)]),
        add_section("fun","Юмористическая статистика",[
            ("most_wrong","Больше всего неправильных прогнозов",most(lambda u: sum(not a[2] for a in player_rows[u]))),
            ("partial_points","Больше всего очков за неточные прогнозы",most(lambda u: sum(a[3] for a in player_rows[u] if not a[2] and a[3]>0),"points")),
            ("popular_miss","Самый популярный несбывшийся выбор",extreme([dict(category=LABELS[f],answer=names.get(v,v),count=len(e),events=list(dict.fromkeys(e))) for (f,v),e in miss_pick.items()],"count")),
            ("unexpected_hit","Самый редкий точный выбор на одном этапе",extreme(exact_pick,"count",smallest=True)),
            ("mass_miss","Больше всего ошибившихся в одной категории этапа",extreme([dict(event=e,category=LABELS[f],count=c) for (_,e,f),c in single_category.items()],"count")),
            ("wrong_winner_streak","Серия неверных прогнозов на победителя",streak("wrong_p1"))]),
    ]
    fact_keys = (("battle","record"),("battle","min_gap"),("events","unpredictable"),("events","predictable"),
        ("crazy","most_hits"),("crazy","examples"),("ferrari","drought"),("ferrari","most_positive"),("records","gap"),
        ("records","positions"),("records","wins"),("fun","partial_points"),("fun","mass_miss"),("fun","unexpected_hit"))
    metrics = {(s["id"],m["id"]):m for s in sections for m in s["metrics"]}
    facts = [dict(section=s, **metrics[s,k]) for s,k in fact_keys if metrics[s,k]["value"]]
    for fact in facts:
        if fact["section"] == "crazy" and fact["id"] == "examples":
            fact["value"] = fact["value"][:1]
    return dict(schema_version=1, season=YEAR, league=league, include_finale=include_finale,
                rounds=[dict(round=r, event=e) for r,e,_,_ in events],
                sections=sections, ceremony_facts=facts, warnings=warnings)
