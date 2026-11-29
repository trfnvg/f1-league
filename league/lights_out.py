"""Reaction-game practice and account-bound arcade attempts."""
import json
import secrets
from dataclasses import dataclass
from datetime import timedelta
from itertools import groupby

from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.db import transaction
from django.db.models import Count, F, Subquery, Window
from django.db.models.functions import RowNumber
from django.http import HttpResponseForbidden, JsonResponse
from django.shortcuts import render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from . import arcade_library as library
from .calendar_event_sync import thursday_deadline
from .models import ArcadeCompetition, ArcadeSettings, Event, LeagueSeasonEntry, LightsOutAttempt, RaceCalendarRound, Season


GAME = "lights-out"
TICKS_PER_MS = 100_000
MAX_TICKS = 10_000 * TICKS_PER_MS
FIRST_LAMP_MS = 300
LAMP_INTERVAL_MS = 1000
MIN_HOLD_MS = 450
MAX_HOLD_MS = 2300
MAX_STARTS_PER_MINUTE = 40
MAX_ATTEMPT_AGE = timedelta(seconds=25)
LEAGUE_BOARD_LIMIT = 5
SERIES_LIMIT = 5
PENALTY_TICKS = 1000 * TICKS_PER_MS


@dataclass(frozen=True)
class SeriesLeader:
    user: User
    score: int

    @property
    def user_id(self):
        return self.user.pk


def format_ticks(ticks):
    if ticks is None:
        return "—"
    whole, fractional = divmod(ticks, TICKS_PER_MS)
    suffix = f"{fractional:05d}".rstrip("0")
    return f"{whole},{suffix}" if suffix else str(whole)


def finale_deadline(year):
    """Read the same prediction deadline as the stage, never create an event on GET."""
    race = RaceCalendarRound.objects.filter(season_year=year, circuit="yas-marina").select_related("prediction_event").first()
    if race and race.prediction_event and race.prediction_event.season_year == year:
        return race.prediction_event.deadline
    deadline = Event.objects.filter(season_year=year, circuit="yas-marina").values_list("deadline", flat=True).first()
    if deadline:
        return deadline
    return thursday_deadline(race.starts_on) if race else None


def rows_for(attempts):
    attempts = attempts.filter(user__is_active=True, user__is_staff=False).order_by()
    counts = dict(attempts.values("user_id").annotate(count=Count("pk")).values_list("user_id", "count"))
    best = (attempts.filter(score__isnull=False, finished_at__isnull=False)
            .annotate(pick=Window(RowNumber(), partition_by=[F("user_id")],
                                 order_by=[F("score").asc(), F("finished_at").asc(), F("pk").asc()]))
            .filter(pick=1).select_related("user").order_by("score", "finished_at", "user_id"))
    rows = [{"user_id": row.user_id, "username": row.user.get_full_name().strip() or row.user.username,
             "score": row.score, "attempts": counts[row.user_id], "rank": rank}
            for rank, row in enumerate(best, 1)]
    return rows, sum(counts.values())


def series_attempts(contest):
    return LightsOutAttempt.objects.filter(
        competition=contest, series_slot__isnull=False,
        started_at__gte=contest.opened_at, started_at__lt=contest.event.deadline,
    )


def resolved_attempt(attempt, through, deadline):
    if attempt.score is not None and attempt.finished_at and attempt.finished_at <= through:
        return attempt.score, attempt.finished_at
    expires = min(attempt.started_at + MAX_ATTEMPT_AGE, deadline)
    # Closing the page, losing connection or ignoring the signal must not
    # let a player reroll an already issued slot.
    if expires <= through:
        return PENALTY_TICKS, expires
    return None


def mean_ticks(total):
    return (total + SERIES_LIMIT // 2) // SERIES_LIMIT


def empty_series(number=1, *, open_for_play=True):
    return {
        "number": number, "used": 0, "completed": 0, "limit": SERIES_LIMIT, "waiting_ms": 0,
        "average_label": "—",
        "slots": [{"state": "next" if i == 0 and open_for_play else "empty", "label": "—"}
                  for i in range(SERIES_LIMIT)],
    }


def series_state(contest, user, now=None):
    now = now or timezone.now()
    deadline = contest.event.deadline
    through = min(now, deadline)
    history = series_attempts(contest).filter(user=user, started_at__lte=through)
    latest = history.order_by("-series_number").values("series_number")[:1]
    attempts = {a.series_slot: a for a in history.filter(series_number=Subquery(latest))}
    last = next(iter(attempts.values()), None)
    if last is None:
        return empty_series(open_for_play=now < deadline)
    slots, pending, times = [], [], []
    for number in range(1, SERIES_LIMIT + 1):
        attempt = attempts.get(number)
        if not attempt:
            state = "next" if number == len(attempts) + 1 and now < deadline and not pending else "empty"
            label = "—"
        elif outcome := resolved_attempt(attempt, through, deadline):
            score, _ = outcome
            penalty = attempt.is_penalty or attempt.score is None or attempt.finished_at != outcome[1]
            state, label = ("penalty" if penalty else "done"), format_ticks(score)
            times.append(score)
        else:
            state, label = "active", "…"
            pending.append(min(attempt.started_at + MAX_ATTEMPT_AGE, deadline))
        slots.append({"state": state, "label": label})
    return {
        "number": last.series_number, "used": len(attempts), "completed": len(times),
        "limit": SERIES_LIMIT, "slots": slots,
        "average_label": format_ticks(mean_ticks(sum(times))) + " мс" if len(times) == SERIES_LIMIT else "—",
        "waiting_ms": max(1, int((max(pending) - now).total_seconds() * 1000) + 1) if pending else 0,
    }


def uses_series(contest):
    return bool(contest and contest.opened_at and (not contest.frozen_at or not contest.standings
        or all(row.get("series") for row in contest.standings)))


def standings(contest, *, through=None, eligible_users=None):
    if not contest.opened_at:
        return [], 0
    deadline = contest.event.deadline
    through = min(through or timezone.now(), deadline)
    attempts = series_attempts(contest).filter(started_at__lte=through, user__is_active=True, user__is_staff=False)
    if eligible_users is not None:
        attempts = attempts.filter(user_id__in=eligible_users)
    best, counts = {}, {}
    ordered = attempts.select_related("user").order_by("user_id", "series_number", "series_slot")
    for (user_id, _), series in groupby(ordered.iterator(), key=lambda a: (a.user_id, a.series_number)):
        batch = list(series)
        counts[user_id] = counts.get(user_id, 0) + len(batch)
        if len(batch) != SERIES_LIMIT or any(a.series_abandoned for a in batch):
            continue
        outcomes = [resolved_attempt(a, through, deadline) for a in batch]
        if None in outcomes:
            continue
        # Compare exact sums (all series have the same denominator). Ties
        # favour the player who achieved that result first.
        rank_key = (sum(score for score, _ in outcomes), max(finished for _, finished in outcomes), user_id)
        if user_id not in best or rank_key < best[user_id][0]:
            best[user_id] = rank_key, batch[0].user
    return [
        {"user_id": uid, "username": user.get_full_name().strip() or user.username,
         "score": mean_ticks(ticks), "attempts": counts[uid], "rank": rank, "series": True}
        for rank, ((ticks, _, uid), user) in enumerate(sorted(best.values(), key=lambda item: item[0]), 1)
    ], sum(counts.values())


def prize_leader(contest, through, eligible_users):
    if contest.frozen_at and through >= contest.event.deadline:
        # Keep already finalised events on their original rules.
        eligible_ids = set(eligible_users.values_list("user_id", flat=True))
        rows = [row for row in contest.standings if row["user_id"] in eligible_ids]
    else:
        rows, _ = standings(contest, through=through, eligible_users=eligible_users)
    users = User.objects.filter(is_active=True, is_staff=False).in_bulk(row["user_id"] for row in rows)
    return next((SeriesLeader(users[row["user_id"]], row["score"])
                 for row in rows if row["user_id"] in users), None)


def league_board_for(request, contest, rows):
    """Project the current arcade standings onto the viewer's active league."""
    entries = LeagueSeasonEntry.objects.filter(
        membership__is_active=True, membership__league_id=F("league_season__league_id"),
        league_season__league__archived_at__isnull=True,
    )
    if contest:
        entries = entries.filter(league_season__season__year=contest.event.season_year)
    else:
        entries = entries.filter(league_season__season__is_active=True)
    own_entries = list(entries.filter(membership__user=request.user).select_related(
        "league_season__league").order_by("league_season__league__created_at", "league_season__league_id"))
    remembered = request.session.get("active_friend_league")
    own = next((e for e in own_entries if str(e.league_season.league_id) == remembered),
               own_entries[0] if own_entries else None)
    if not own:
        return None
    members = set(entries.filter(league_season_id=own.league_season_id, membership__user__is_active=True,
        membership__user__is_staff=False).values_list("membership__user_id", flat=True))
    leaders = []
    for row in rows:
        if row["user_id"] in members:
            leaders.append({"rank": len(leaders) + 1, "username": row["username"],
                            "score_label": format_ticks(row["score"]),
                            "is_current_user": row["user_id"] == request.user.pk})
            if len(leaders) == LEAGUE_BOARD_LIMIT:
                break
    return {"name": own.league_season.league.name, "rows": leaders}


def board_data(request, contest):
    if contest:
        rows, total = (contest.standings, contest.total_attempts) if contest.frozen_at else standings(contest)
    else:
        rows, total = rows_for(LightsOutAttempt.objects.filter(series_slot__isnull=True))
    user = request.user
    mine = next((row for row in rows if row["user_id"] == user.pk), None)
    return {"best": mine["score"] if mine else None,
            "best_label": format_ticks(mine["score"]) + " мс" if mine else "—", "total": total,
            "league_board": league_board_for(request, contest, rows),
            "series": series_state(contest, user) if uses_series(contest) else None,
            "rows": [{**row, "score_label": format_ticks(row["score"]),
                      "is_current_user": row["user_id"] == user.pk} for row in rows[:20]]}


def practice(request, deadline=None, league_board=None):
    now = timezone.now()
    if deadline is None:
        year = (Season.objects.filter(is_active=True).values_list("year", flat=True).first()
                or timezone.localdate(now).year)
        deadline = finale_deadline(year)
    return render(request, "arcade_lights_out.html", {
        "arcade_test_mode": True, "server_ms": int(now.timestamp() * 1000), "league_board": league_board,
        "series": empty_series(),
        "deadline_ms": int(deadline.timestamp() * 1000) if deadline else "",
    })


@never_cache
@login_required
@require_GET
def preview(request):
    if not request.user.is_active or not request.user.is_staff:
        return HttpResponseForbidden()
    return practice(request)


@never_cache
@login_required
@require_GET
def play(request):
    settings, contest = library.selected_contest()
    library.require_game_access(request, GAME, settings, contest, allow_wheel=True)
    contest = contest if contest and contest.game_key == GAME else None
    if contest:
        contest = library.freeze(contest)
    now = timezone.now()
    active = _open_contest(settings, contest, now)
    free_play = GAME in library.permanent_games(settings)
    shown_contest = contest if active or (contest and contest.frozen_at and not free_play) else None
    deadline = contest.event.deadline if contest else None
    results = board_data(request, shown_contest)
    if request.user.is_staff:
        return practice(request, deadline, results["league_board"])
    context = {
        **results, "server_ms": int(now.timestamp() * 1000),
        "deadline_ms": int(deadline.timestamp() * 1000) if deadline else "",
        "ranking_event": shown_contest.event if shown_contest else None,
        "ranking_title": (f"Зачёт этапа · R{shown_contest.event.round_number} · {shown_contest.event.name}"
                          if shown_contest else "Глобальный рейтинг"),
        "ranking_frozen": bool(shown_contest and shown_contest.frozen_at),
        "average_ranking": uses_series(shown_contest),
        "scoring_open": active or free_play,
        "attempt_start_url": reverse("league:lights_out_start"),
        "attempt_finish_url": reverse("league:lights_out_finish"),
        "arcade_game_key": GAME,
    }
    if contest and library.rewards.wheel_window_is_open(contest.event, now):
        context.update(library.wheel_context(request, contest))
        if context["wheel_leader"]:
            context["wheel_leader_time"] = format_ticks(context["wheel_leader"].score)
            context["wheel_leader_series"] = bool(contest.standings and contest.standings[0].get("series"))
    return render(request, "arcade_lights_out.html", context)


def _open_contest(settings, contest, now):
    return bool(settings and settings.public_enabled and contest and contest.game_key == GAME
                and not contest.frozen_at and contest.opened_at and contest.opened_at <= now < contest.event.deadline
                and settings.competition_event_id == contest.event_id and settings.active_game == GAME
                and contest.event.status != Event.Status.SCORED)


@never_cache
@login_required
@require_POST
@transaction.atomic
def start(request):
    if request.user.is_staff:
        return JsonResponse({"error": "Тестовые попытки не входят в зачёт."}, status=403)
    restart = False
    if request.content_type == "application/json":
        try:
            payload = json.loads(request.body) if len(request.body) <= 1024 else None
            if not isinstance(payload, dict) or set(payload) - {"restart"} or type(payload.get("restart", False)) is not bool:
                raise ValueError
            restart = payload.get("restart", False)
        except (ValueError, RecursionError):
            return JsonResponse({"error": "Не удалось прочитать параметры старта."}, status=400)
    # Serialize start-rate checks for a player across tabs and devices.
    User.objects.select_for_update().only("pk").get(pk=request.user.pk)
    settings, contest = library.selected_contest()
    now = timezone.now()
    competitive = _open_contest(settings, contest, now)
    if not competitive and GAME not in library.permanent_games(settings):
        return JsonResponse({"error": "Зачёт закрыт."}, status=403)
    expected_event = request.headers.get("X-Lights-Out-Event")
    if expected_event is not None and expected_event != (str(contest.event_id) if competitive else ""):
        return JsonResponse({"error": "Зачёт изменился. Обнови страницу перед стартом."}, status=409)
    slot = None
    number = 1
    progress = None
    abandoned_number = None
    if competitive:
        contest = ArcadeCompetition.objects.select_for_update().select_related("event").get(pk=contest.pk)
        now = timezone.now()
        if not _open_contest(ArcadeSettings.objects.filter(pk=1).first(), contest, now):
            return JsonResponse({"error": "Зачёт закрыт."}, status=403)
        progress = series_state(contest, request.user, now)
        if progress["waiting_ms"] and not restart:
            return JsonResponse({"error": "Дождись завершения предыдущей попытки.", "series": progress}, status=409)
        if restart and progress["used"] and progress["completed"] < SERIES_LIMIT:
            abandoned_number = progress["number"]
        if progress["used"] == SERIES_LIMIT or abandoned_number is not None:
            progress = empty_series(progress["number"] + 1)
        number = progress["number"]
        slot = progress["used"] + 1
    if LightsOutAttempt.objects.filter(user=request.user, started_at__gte=now-timedelta(minutes=1)).count() >= MAX_STARTS_PER_MINUTE:
        return JsonResponse({"error": "Слишком много стартов подряд. Подожди минуту."}, status=429)
    if abandoned_number is not None:
        series_attempts(contest).filter(user=request.user, series_number=abandoned_number).update(series_abandoned=True)
    hold = MIN_HOLD_MS + secrets.randbelow(MAX_HOLD_MS-MIN_HOLD_MS+1)
    attempt = LightsOutAttempt.objects.create(user=request.user, hold_ms=hold,
        competition=contest if competitive else None, series_number=number, series_slot=slot)
    if progress is not None:
        progress["used"] = slot
        progress["slots"][slot - 1] = {"state": "active", "label": "…"}
    return JsonResponse({"attempt_id": attempt.pk, "hold_ms": hold, "series_slot": slot, "series": progress})


@never_cache
@login_required
@require_POST
@transaction.atomic
def finish(request):
    if request.user.is_staff:
        return JsonResponse({"error": "Тестовые попытки не входят в зачёт."}, status=403)
    try:
        payload = json.loads(request.body) if len(request.body) <= 1024 else None
        if not isinstance(payload, dict) or set(payload) != {"attempt_id", "reaction_ticks"}:
            raise ValueError
        pk, ticks = payload["attempt_id"], payload["reaction_ticks"]
        if type(pk) is not int or not 0 < pk < 2**63:
            raise ValueError
        if ticks is not None and (type(ticks) is not int or not 0 <= ticks <= MAX_TICKS):
            raise ValueError
    except (ValueError, UnicodeDecodeError, RecursionError):
        return JsonResponse({"error": "Некорректный результат."}, status=400)
    stub = LightsOutAttempt.objects.filter(pk=pk, user=request.user).only("competition_id").first()
    if not stub:
        return JsonResponse({"error": "Попытка не найдена."}, status=404)
    contest = (ArcadeCompetition.objects.select_for_update().select_related("event").get(pk=stub.competition_id)
               if stub.competition_id else None)
    attempt = LightsOutAttempt.objects.select_for_update().get(pk=stub.pk, user=request.user)
    if attempt.series_abandoned:
        return JsonResponse({"error": "Серия уже перезапущена."}, status=409)
    if contest and attempt.series_slot is None:
        return JsonResponse({"error": "Правила обновились. Начни серию из пяти попыток."}, status=409)
    score = PENALTY_TICKS if ticks is None and attempt.series_slot is not None else ticks
    if attempt.finished_at:
        if attempt.score is not None and attempt.score == score:
            return JsonResponse(board_data(request, contest))
        return JsonResponse({"error": "Попытка уже завершена."}, status=409)
    now = timezone.now()
    attempt.finished_at = now
    attempt.save(update_fields=("finished_at",))
    if score is None:
        return JsonResponse({"ok": True})
    settings = ArcadeSettings.objects.filter(pk=1).first()
    if not (_open_contest(settings, contest, now) if contest else GAME in library.permanent_games(settings)):
        return JsonResponse({"error": "Зачёт уже закрыт. Результат не сохранён."}, status=409)
    duration = now - attempt.started_at
    min_ms = FIRST_LAMP_MS + 4*LAMP_INTERVAL_MS + attempt.hold_ms + (ticks or 0)/TICKS_PER_MS
    # Monotonic input timing is measured on the device. The server checks its
    # issued attempt window, not individual frames or physical key presses.
    if duration >= MAX_ATTEMPT_AGE or (ticks is not None and duration < timedelta(milliseconds=min_ms-25)):
        return JsonResponse({"error": "Время попытки не соответствует отсчёту."}, status=400)
    attempt.score = score
    attempt.is_penalty = ticks is None
    attempt.save(update_fields=("score", "is_penalty"))
    return JsonResponse(board_data(request, contest))
