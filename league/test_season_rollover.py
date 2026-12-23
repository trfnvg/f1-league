from datetime import datetime, timedelta, timezone
from importlib import import_module
from io import StringIO
from types import SimpleNamespace
from unittest.mock import patch

from django.apps import apps
from django.contrib.auth.models import User
from django.core.management import call_command
from django.db import connection
from django.test import TestCase
from django.urls import reverse

from .forms import PredictionForm
from .models import DriverProfile, Event, League, LeagueMembership, LeagueSeason, LeagueSeasonEntry, Prediction, RaceCalendarRound, Result, Score, Season


prepare_season = import_module("league.migrations.0081_prepare_season_2027").prepare_season
NOW = datetime(2026, 12, 23, 12, tzinfo=timezone.utc)


class SeasonRolloverTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.player = User.objects.create_user(username="season-rollover-player")
        cls.archive = Season.objects.get(year=2026)
        cls.final = Event.objects.create(season_year=2026, round_number=25, name="Финал 2026",
            deadline=NOW-timedelta(days=12), status=Event.Status.SCORED)
        cls.prediction = Prediction.objects.create(event=cls.final, user=cls.player, p1="norris")
        Prediction.objects.filter(pk=cls.prediction.pk).update(created_at=cls.final.deadline-timedelta(days=1))
        Result.objects.create(event=cls.final, p1="norris", published_at=NOW-timedelta(days=11))
        cls.score = Score.objects.create(event=cls.final, user=cls.player, points=41)
        cls.league = League.objects.create(owner=cls.player, name="Fastlap Main", legacy_key="original-friends")
        cls.member = LeagueMembership.objects.create(league=cls.league, user=cls.player)
        old = LeagueSeason.objects.create(league=cls.league, season=cls.archive,
            start_event=cls.final, ruleset="paddock", is_legacy=True)
        LeagueSeasonEntry.objects.create(league_season=old, membership=cls.member, first_event=cls.final)
        prepare_season(apps, SimpleNamespace(connection=connection))

    def test_rollover_keeps_points_and_membership_and_switches_visible_season(self):
        self.client.force_login(self.player)
        url = reverse("league:friend_league", args=[self.league.pk])
        current = self.client.get(url)
        self.assertEqual(current.context["season"].year, 2027)
        self.assertContains(current, url + "?year=2026")
        self.assertContains(current, "Гран-при Бахрейна")
        self.assertContains(current, 'classification-stage-header', count=24)
        self.assertEqual([event.round_number for event in current.context["table_events"]], list(range(1, 25)))
        self.assertContains(current, 'aria-label="Сезоны лиги"')
        self.assertNotContains(self.client.get(reverse("league:home")), 'aria-label="Сезон чемпионата"')
        archived = self.client.get(url + "?year=2026")
        self.assertTrue(archived.context["season"].is_archived)
        self.assertEqual(archived.context["rows"][0]["total"], 41)
        self.assertContains(archived, "Сезон завершён")
        score_url = reverse("league:friend_league_score", args=[self.league.pk, self.final.pk, self.player.pk])
        self.assertEqual(self.client.get(score_url).status_code, 200)
        outsider = User.objects.create_user(username="season-rollover-outsider")
        self.client.force_login(outsider)
        self.assertEqual(self.client.get(url + "?year=2026").status_code, 404)

    def test_calendar_and_predictions_use_the_2027_schedule_and_grid(self):
        rounds = RaceCalendarRound.objects.filter(season_year=2027)
        self.assertEqual(rounds.count(), 24)
        self.assertEqual(rounds.filter(has_sprint=True).count(), 10)
        self.assertEqual(rounds.filter(prediction_event__isnull=False).count(), 24)
        round_one = rounds.get(round_number=1)
        self.assertEqual(round_one.circuit, "bahrain")
        self.assertEqual(round_one.race_at, datetime(2027, 3, 14, 15, tzinfo=timezone.utc))
        self.assertFalse(rounds.filter(practice1_at__isnull=True).exists())
        self.assertEqual(DriverProfile.objects.filter(season_year=2027).count(), 22)
        self.assertEqual(DriverProfile.objects.filter(season_year=2027).values("team").distinct().count(), 11)
        new_choices = dict(PredictionForm(event=round_one.prediction_event).fields["p1"].choices)
        self.assertIn("camara", new_choices)
        self.assertNotIn("ocon", new_choices)
        self.assertIn("ocon", dict(PredictionForm(event=self.final).fields["p1"].choices))
        self.assertEqual(self.client.get(reverse("league:calendar")).context["calendar_year"], 2027)
        self.assertContains(self.client.get(reverse("league:drivers") + "?season=2027"), "Рафаэл Камара")

    def test_predictions_open_at_the_configured_boundary(self):
        first = Event.objects.get(season_year=2027, round_number=1)
        url = reverse("league:event_detail", args=[first.pk])
        with patch("league.models.timezone.now", return_value=first.predictions_open_at-timedelta(seconds=1)):
            self.client.force_login(self.player)
            response = self.client.get(url)
            self.assertContains(response, "Приём прогнозов начнётся 5 марта в 00:00&nbsp;МСК.")
            self.assertContains(response, 'data-default-panel="stage-prediction"')
            self.assertContains(self.client.get(reverse("league:home")), "Приём прогнозов откроется 5 марта в 00:00&nbsp;МСК.")
            self.assertContains(self.client.get(reverse("league:season_predictions")),
                "Приём прогнозов начнётся 5 марта в 00:00&nbsp;МСК.")
            self.assertEqual(self.client.post(url, {"p1": "camara"}).status_code, 302)
            self.assertFalse(Prediction.objects.filter(event=first, user=self.player).exists())
        with patch("league.models.timezone.now", return_value=first.predictions_open_at):
            self.assertEqual(first.voting_state(), "open")
            response = self.client.post(url, {"p1": "camara", "p2": "norris", "p3": "piastri",
                "pole": "norris", "sprint_qualifying_winner": "norris", "sprint_winner": "piastri",
                "fastest_lap": "camara", "driver_of_day": "camara", "safety_car_count": 0, "dnf_count": 0})
            self.assertEqual(response.status_code, 302)
        self.assertEqual(Prediction.objects.get(event=first, user=self.player).p1, "camara")

    def test_reapply_and_recalculate_do_not_rewrite_archived_or_draft_results(self):
        first = Event.objects.get(season_year=2027, round_number=1)
        Result.objects.create(event=first, p1="norris")
        prepare_season(apps, SimpleNamespace(connection=connection))
        call_command("calc_scores", stdout=StringIO())
        self.assertEqual(LeagueSeasonEntry.objects.filter(membership=self.member).count(), 2)
        self.score.refresh_from_db()
        first.refresh_from_db()
        self.assertEqual(self.score.points, 41)
        self.assertEqual(first.status, Event.Status.OPEN)
        self.assertIsNone(first.result.published_at)
