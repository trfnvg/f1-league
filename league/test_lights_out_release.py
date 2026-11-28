from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .arcade_library import freeze
from .arcade_rewards import best_event_arcade_attempt
from .lights_out import format_ticks
from .models import (
    ArcadeCompetition, ArcadeSettings, Event, League, LeagueMembership, LeagueSeason, LeagueSeasonEntry,
    LightsOutAttempt, Prediction, Season,
)


@override_settings(STORAGES={
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
})
class LightsOutReleaseTests(TestCase):
    def setUp(self):
        self.now = timezone.now()
        self.player = User.objects.create_user("new-racer")
        self.rival = User.objects.create_user("rival")
        self.staff = User.objects.create_user("staff-racer", is_staff=True)
        year = Season.get_active().year
        self.event = Event.objects.create(name="Яс-Марина · тест", round_number=99, season_year=year,
            deadline=self.now + timedelta(hours=1), race_datetime=self.now + timedelta(hours=2))
        self.settings, _ = ArcadeSettings.objects.update_or_create(pk=1, defaults={
            "library_games": [], "public_enabled": False, "competition_event": None, "competition_opened_at": None,
        })
        self.control = reverse("league:arcade_control")
        self.play = reverse("league:arcade_game", args=["lights-out"])
        self.start = reverse("league:lights_out_start")
        self.finish = reverse("league:lights_out_finish")
        self.client.force_login(self.player)

    def assign(self, action):
        self.client.force_login(self.staff)
        response = self.client.post(self.control, {
            "active_game": "lights-out", "competition_event": self.event.pk, "action": action,
        })
        self.assertEqual(response.status_code, 302)
        self.client.force_login(self.player)
        return ArcadeCompetition.objects.get(event=self.event)

    def issue(self):
        response = self.client.post(self.start)
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertGreaterEqual(data["hold_ms"], 450)
        self.assertLessEqual(data["hold_ms"], 2300)
        return LightsOutAttempt.objects.get(pk=data["attempt_id"])

    def complete(self, attempt, ticks, when=None):
        with patch("league.lights_out.timezone.now", return_value=when or attempt.started_at + timedelta(seconds=8)):
            return self.client.post(self.finish, data={"attempt_id": attempt.pk, "reaction_ticks": ticks},
                                    content_type="application/json")

    def make_league(self, name, *members):
        group = League.objects.create(owner=members[0], name=name)
        season = LeagueSeason.objects.create(league=group, season_id=Season.objects.get(year=self.event.season_year).pk,
                                             start_event=self.event)
        for user in members:
            LeagueSeasonEntry.objects.create(league_season=season, first_event=self.event,
                membership=LeagueMembership.objects.create(league=group, user=user))
        return group

    def test_draft_does_not_publish_then_admin_can_open(self):
        self.assertEqual(self.client.get(self.play).status_code, 404)
        draft = self.assign("select")
        self.assertIsNone(draft.opened_at)
        self.assertEqual(self.client.get(self.play).status_code, 404)
        self.assertEqual(self.client.post(self.start).status_code, 403)
        contest = self.assign("publish")
        self.assertIsNotNone(contest.opened_at)
        self.assertContains(self.client.get(reverse("league:arcade")), self.play)
        page = self.client.get(self.play)
        self.assertContains(page, self.start)
        self.assertContains(page, "Яс-Марина · тест")
        self.assertEqual(self.client.post(self.start, HTTP_X_LIGHTS_OUT_EVENT="").status_code, 409)
        self.assertEqual(self.issue().competition_id, contest.pk)

    def test_saved_time_zero_and_fine_precision_are_ranked_ascending(self):
        contest = self.assign("publish")
        first = self.issue()
        response = self.complete(first, 18_340_002)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["best_label"], "183,40002 мс")
        later = self.issue()
        self.assertEqual(self.complete(later, 18_340_001).json()["best"], 18_340_001)
        self.client.force_login(self.rival)
        fastest = self.issue()
        saved = self.complete(fastest, 0)
        self.assertEqual(saved.status_code, 200)
        self.assertEqual(saved.json()["best_label"], "0 мс")
        self.assertEqual([r["user_id"] for r in saved.json()["rows"]], [self.rival.pk, self.player.pk])
        self.assertEqual(self.complete(fastest, 0).status_code, 200)  # safe retry
        self.assertEqual(self.complete(fastest, 1).status_code, 409)
        self.assertContains(self.client.get(self.play), 'data-best-ticks="0"')
        Prediction.objects.create(user=self.rival,event=self.event)
        Prediction.objects.create(user=self.player,event=self.event)
        with patch("league.lights_out.timezone.now", return_value=self.event.deadline+timedelta(seconds=1)):
            self.assertEqual(freeze(contest).standings[0]["score"], 0)
            self.assertEqual(best_event_arcade_attempt(self.event, game_key="lights-out", opened_at=contest.opened_at).pk, fastest.pk)
            page = self.client.get(self.play)
            self.assertContains(page, "Результаты зафиксированы")
            self.assertContains(page, "0 мс · лучшее время")
            self.assertNotContains(page, "data-start-url")
            self.assertContains(self.client.get(reverse("league:arcade")), self.play + "#arcade-wheel-panel")

    def test_owner_timing_pause_and_deadline_are_enforced(self):
        contest = self.assign("publish")
        bad = self.issue()
        self.client.force_login(self.rival)
        self.assertEqual(self.complete(bad, 100).status_code, 404)
        self.client.force_login(self.player)
        self.assertEqual(self.complete(bad, 100, bad.started_at + timedelta(seconds=1)).status_code, 400)
        self.assertEqual(self.complete(bad, 100).status_code, 409)
        paused = self.issue()
        ArcadeSettings.objects.filter(pk=1).update(public_enabled=False)
        self.assertEqual(self.complete(paused, 100).status_code, 409)
        ArcadeSettings.objects.filter(pk=1).update(public_enabled=True)
        late = self.issue()
        self.assertEqual(self.complete(late, 100, self.event.deadline).status_code, 409)
        self.assertFalse(LightsOutAttempt.objects.filter(competition=contest, score__isnull=False).exists())

    def test_free_play_staff_and_false_start_are_isolated(self):
        self.assign("select")
        ArcadeSettings.objects.filter(pk=1).update(library_games=["lights-out"])
        self.assertContains(self.client.get(self.play), "Глобальный рейтинг")
        attempt = self.issue()
        self.assertIsNone(attempt.competition_id)
        response = self.complete(attempt, None, attempt.started_at+timedelta(seconds=1))
        self.assertEqual(response.status_code, 200)
        attempt.refresh_from_db()
        self.assertIsNotNone(attempt.finished_at)
        self.assertIsNone(attempt.score)
        self.client.force_login(self.staff)
        self.assertEqual(self.client.post(self.start).status_code, 403)
        self.assertNotContains(self.client.get(self.play), "data-start-url")
        self.assertEqual(LightsOutAttempt.objects.count(), 1)

    def test_time_label_does_not_pad_fractional_zeroes(self):
        self.assertEqual([format_ticks(x) for x in [None, 0, 1, 5_701_000, 18_340_000]],
                         ["—", "0", "0,00001", "57,01", "183,4"])

    def test_league_top_uses_same_stage_and_updates_after_saving(self):
        contest = self.assign("publish")
        mates = [self.rival] + [User.objects.create_user(f"league-racer-{i}") for i in range(5)]
        self.make_league("Моя линия старта", self.player, *mates)
        outsider = User.objects.create_user("outside-racer")
        finished = self.now + timedelta(seconds=10)
        LightsOutAttempt.objects.create(user=outsider, competition=contest, score=0, finished_at=finished, hold_ms=500)
        LightsOutAttempt.objects.create(user=self.rival, score=1, finished_at=finished, hold_ms=500)  # free play
        for i, mate in enumerate(mates, 1):
            LightsOutAttempt.objects.create(user=mate, competition=contest, score=i*100, finished_at=finished, hold_ms=500)
        page = self.client.get(self.play)
        self.assertContains(page, "Моя линия старта")
        self.assertEqual(page.context["rows"][0]["username"], outsider.username)
        board = page.context["league_board"]
        self.assertEqual([r["username"] for r in board["rows"]], [u.username for u in mates[:5]])
        self.assertEqual(board["rows"][0]["score_label"], "0,001")
        saved = self.complete(self.issue(), 1)
        self.assertEqual(saved.status_code, 200)
        leaders = saved.json()["league_board"]["rows"]
        self.assertEqual(leaders[0], {"rank": 1, "username": self.player.username,
                                     "score_label": "0,00001", "is_current_user": True})

    def test_league_selection_never_accepts_a_nonmember_scope(self):
        self.assign("publish")
        group = self.make_league("Первая лига", self.player)
        other = self.make_league("Выбранная лига", self.player, self.rival)
        private = self.make_league("Чужая лига", self.rival)
        for remembered, expected in [(other, other.name), (private, group.name)]:
            session = self.client.session
            session["active_friend_league"] = str(remembered.pk)
            session.save()
            self.assertEqual(self.client.get(self.play).context["league_board"]["name"], expected)
        self.client.force_login(User.objects.create_user("no-league"))
        self.assertIsNone(self.client.get(self.play).context["league_board"])
