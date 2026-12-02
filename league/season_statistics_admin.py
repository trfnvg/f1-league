"""Staff-only season report and UTF-8 exports."""
from django.core.exceptions import PermissionDenied
from django.http import Http404, HttpResponse, JsonResponse
from django.template.response import TemplateResponse
from django.views.decorators.http import require_GET

from .season_statistics import collect


KEYS = dict(player="Игрок", event="Этап", round="Раунд", count="Количество", correct="Точные",
    incorrect="Неточные", percent="Точность, %", points="Очки", accuracy="Средняя реализация, %",
    leaders="Первое место", runners_up="Второе место / делёж первого", gap="Разрыв", before="До", after="После",
    positions="Позиции", wins="Ставки на победу", poles="На поул", podium="На подиум",
    opportunities="Все прогнозы в этих категориях", share="Доля, %", text="Текст", mean_place="Среднее место",
    deviation="Стандартное отклонение", category="Категория", answer="Выбор", players="Игроки", events="Этапы")
METHOD = (
    "Для чемпионата — зачёт этапов Fastlap Main с сохранёнными поправками, без сезонных бонусов. "
    "Лидер меняется при изменении состава первого места; при равенстве места делятся. "
    "В участники входят игроки хотя бы с одним зачётным результатом; пропущенный этап прерывает серию.",
    "Для точности — только сделанные прогнозы с известным исходом. Очки за неточное попадание в подиум "
    "считаются очками, но не точными ответами. Максимум суммируется только по сделанным прогнозам; "
    "предсказуемость этапа — среднее индивидуальных процентов от максимума.",
    "Crazy считается сбывшимся, если засчитан в лиге; отсутствие начисления не доказывает, что событие не произошло. "
    "Личные карты учитываются, когда есть подтверждённое начисление и известный ответ. Бонусы колеса, "
    "предметы Vegas, дуэли и сезонные прогнозы не увеличивают максимум за отдельные ответы.",
    "Подиум Ferrari — любой из слотов P1–P3, включая победу. В позитивные прогнозы также входят поул, спринт, "
    "квалификация к спринту, лучший круг и гонщик дня, но не сходы и штрафы. "
    "В сводке категорий полностью угаданный подиум и отдельные точные позиции показаны раздельно.",
)


def display(value):
    if value is None or value == []:
        return "—"
    if isinstance(value, dict):
        return " · ".join(f"{KEYS.get(key, key)}: {display(item)}" for key, item in value.items())
    if isinstance(value, list):
        return ", ".join(map(display, value))
    return str(value).replace(".", ",") if isinstance(value, float) else str(value)


def text_report(report):
    output = [f"FASTLAP · ИТОГИ СЕЗОНА {report['season']}", report["league"] or "Fastlap Main",
        "Завершённые рассчитанные этапы" + ("" if report["include_finale"] else " до Абу-Даби"), ""]
    if report["rounds"]:
        output += ["Этапы: " + "; ".join(f"R{r['round']} {r['event']}" for r in report["rounds"]), ""]
    for i, section in enumerate(report["sections"], 1):
        output.append(f"{i}. {section['title']}")
        for metric in section["metrics"]:
            value = metric["value"]
            if isinstance(value, list) and value:
                output += [metric["title"] + ":", *("  • " + display(item) for item in value)]
            else:
                output.append(f"{metric['title']}: {display(value)}")
        output.append("")
    output.append("ФАКТЫ ДЛЯ ЦЕРЕМОНИИ")
    for fact in report["ceremony_facts"]:
        value = fact["value"]
        output.append(f"• {fact['title']}: " + ("; ".join(map(display, value)) if isinstance(value, list) else display(value)))
    if not report["ceremony_facts"]:
        output.append("—")
    output += ["", "КАК ПОСЧИТАНО", *report["methodology"], *report["warnings"], ""]
    return "\n".join(output)


@require_GET
def stats_view(request, admin_site):
    if not request.user.is_superuser:
        raise PermissionDenied
    format_ = request.GET.get("format")
    if format_ not in {None, "txt", "json"}:
        raise Http404
    report = collect(include_finale=request.GET.get("finale") == "1")
    report["methodology"] = METHOD
    filename = "fastlap_season_2026_statistics"
    if format_ == "json":
        response = JsonResponse(report, json_dumps_params={"ensure_ascii": False, "indent": 2})
    else:
        text = text_report(report)
        if not format_:
            return TemplateResponse(request, "admin/league/season_statistics.html", {
                **admin_site.each_context(request), "title": "Статистика FASTLAP 2026",
                "report": report, "text": text,
            })
        response = HttpResponse(text, content_type="text/plain; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{filename}.{format_}"'
    return response
