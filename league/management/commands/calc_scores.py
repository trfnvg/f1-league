from django.core.management.base import BaseCommand

from django.utils import timezone

from league.models import Event, Season, SeasonResult
from league.scoring import calculate_season_scores, publish_event_scores


class Command(BaseCommand):
    help = "Recalculate published results for seasons outside the archive"

    def handle(self, *args, **options):
        event_updates = 0
        season_updates = 0

        archived_years = Season.objects.filter(is_archived=True).values("year")
        events = Event.objects.filter(status=Event.Status.SCORED, result__published_at__isnull=False,
            deadline__lte=timezone.now()).exclude(season_year__in=archived_years)
        for event in events:
            _, rows = publish_event_scores(event)
            event_updates += len(rows)

        season_years = SeasonResult.objects.exclude(season_year__in=archived_years).values_list("season_year", flat=True)
        for season_year in season_years:
            season_updates += calculate_season_scores(season_year)

        self.stdout.write(
            self.style.SUCCESS(
                f"Updated event scores: {event_updates}; updated season scores: {season_updates}"
            )
        )
