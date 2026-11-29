from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .arcade_library import freeze
from .arcade_rewards import best_event_arcade_attempt, spin_event_wheel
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
        self.clock = self.now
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

    def issue(self, *, restart=False):
        with patch("league.lights_out.timezone.now", return_value=self.clock):
            response = self.client.post(self.start, data={"restart": restart}, content_type="application/json")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertGreaterEqual(data["hold_ms"], 450)
        self.assertLessEqual(data["hold_ms"], 2300)
        return LightsOutAttempt.objects.get(pk=data["attempt_id"])

    def complete(self, attempt, ticks, when=None):
        self.clock = when or attempt.started_at + timedelta(seconds=8)
        with patch("league.lights_out.timezone.now", return_value=self.clock):
            return self.client.post(self.finish, data={"attempt_id": attempt.pk, "reaction_ticks": ticks},
                                    content_type="application/json")

    def get_game(self):
        with patch("league.lights_out.timezone.now", return_value=self.clock):
            return self.client.get(self.play)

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
        self.clock = timezone.now()
        self.assertEqual(self.issue().competition_id, contest.pk)

    def test_series_average_includes_false_starts_and_only_complete_series_rank(self):
        contest = self.assign("publish")
        self.clock = timezone.now()
        legacy = LightsOutAttempt.objects.create(user=self.player, competition=contest, score=0,
            finished_at=self.clock, hold_ms=500)
        self.assertEqual(self.complete(legacy, 0, self.clock).status_code, 409)
        for i, score in enumerate([18_340_005, 20_000_000, None, 25_000_000, 30_000_000], 1):
            attempt = self.issue()
            self.assertEqual(attempt.series_slot, i)
            saved = self.complete(attempt, score)
            self.assertEqual(saved.status_code, 200)
            self.assertEqual(saved.json()["series"]["completed"], i)
            if i < 5:
                self.assertEqual(saved.json()["rows"], [])
            if score is None:
                self.assertEqual(self.complete(attempt, None).json()["series"]["completed"], i)
        self.assertEqual(saved.json()["best_label"], "386,68001 мс")
        self.assertContains(self.get_game(), 'data-series-completed="5"')
        self.assertContains(self.get_game(), "Новая серия")
        self.client.force_login(self.rival)
        for score in [20_000_000, 25_000_000, 25_000_000, 25_000_000, 25_000_000]:
            fastest = self.issue()
            saved = self.complete(fastest, score)
            self.assertEqual(saved.status_code, 200)
        self.assertEqual(saved.json()["best_label"], "240 мс")
        self.assertEqual([r["user_id"] for r in saved.json()["rows"]], [self.rival.pk, self.player.pk])
        self.assertEqual(self.complete(fastest, 25_000_000).status_code, 200)
        self.assertEqual(self.complete(fastest, 1).status_code, 409)
        Prediction.objects.create(user=self.rival,event=self.event)
        Prediction.objects.create(user=self.player,event=self.event)
        with patch("league.lights_out.timezone.now", return_value=self.event.deadline+timedelta(seconds=1)):
            self.assertEqual(freeze(contest).standings[0]["score"], 24_000_000)
            winner = best_event_arcade_attempt(self.event, game_key="lights-out", opened_at=contest.opened_at)
            self.assertEqual((winner.user_id, winner.score), (self.rival.pk, 24_000_000))
            page = self.client.get(self.play)
            self.assertContains(page, "Результаты зафиксированы")
            self.assertContains(page, "240 мс · среднее за пять стартов")
            self.assertNotContains(page, "data-start-url")
            self.assertContains(self.client.get(reverse("league:arcade")), self.play + "#arcade-wheel-panel")
            spin, created = spin_event_wheel(self.event, self.rival)
            self.assertTrue(created)
            self.assertEqual((spin.winner_id, spin.winner_score), (self.rival.pk, 24_000_000))

    def test_new_series_keep_the_best_complete_average_until_deadline(self):
        contest = self.assign("publish")
        self.clock = timezone.now()
        # Series 1 is compatible with results saved before repeat play was added.
        for score in [20_000_000, 20_000_000, None, 20_000_000, 20_000_000]:
            saved = self.complete(self.issue(), score).json()
        self.assertEqual(saved["series"]["number"], 1)
        self.assertEqual(saved["best_label"], "360 мс")
        for number, reaction, expected_best in [(2, 18_000_000, "180 мс"), (3, 21_000_000, "180 мс")]:
            for slot in range(1, 6):
                attempt = self.issue()
                self.assertEqual((attempt.series_number, attempt.series_slot), (number, slot))
                saved = self.complete(attempt, reaction).json()
                self.assertEqual(saved["series"]["completed"], slot)
            self.assertEqual(saved["series"]["average_label"], "180 мс" if number == 2 else "210 мс")
            self.assertEqual(saved["best_label"], expected_best)
        self.complete(self.issue(), 1)
        page = self.get_game()
        self.assertEqual(page.context["series"]["number"], 4)
        self.assertEqual(page.context["series"]["completed"], 1)
        self.assertEqual(page.context["series"]["average_label"], "—")
        self.assertEqual(page.context["rows"][0]["attempts"], 16)
        self.assertEqual(page.context["best_label"], "180 мс")
        Prediction.objects.create(user=self.player, event=self.event)
        with patch("league.lights_out.timezone.now", return_value=self.event.deadline):
            frozen = freeze(contest)
            self.assertEqual(frozen.standings[0]["score"], 18_000_000)
            self.assertEqual(frozen.total_attempts, 16)
            self.assertEqual(best_event_arcade_attempt(self.event, game_key="lights-out").score, 18_000_000)
            self.assertEqual(self.client.post(self.start).status_code, 403)

    def test_abandoned_slot_counts_as_penalty_and_cannot_be_reissued(self):
        self.assign("publish")
        self.clock = timezone.now()
        self.issue()
        with patch("league.lights_out.timezone.now", return_value=self.clock):
            blocked = self.client.post(self.start)
        self.assertEqual(blocked.status_code, 409)
        self.assertGreater(blocked.json()["series"]["waiting_ms"], 0)
        self.assertEqual(blocked.json()["series"]["slots"][0], {"state": "active", "label": "…"})
        self.clock += timedelta(seconds=26)
        page = self.get_game()
        self.assertContains(page, 'data-series-completed="1"')
        self.assertEqual(page.context["series"]["slots"][0], {"state": "penalty", "label": "1000"})
        for slot in range(2, 6):
            attempt = self.issue()
            self.assertEqual(attempt.series_slot, slot)
            saved = self.complete(attempt, 20_000_000)
        self.assertEqual(saved.json()["best_label"], "360 мс")

    def test_restart_abandons_unfinished_series_even_during_fifth_attempt(self):
        contest = self.assign("publish")
        self.clock = timezone.now()
        for _ in range(5):
            self.assertEqual(self.complete(self.issue(), 40_000_000).status_code, 200)
        for _ in range(4):
            self.assertEqual(self.complete(self.issue(), 0).status_code, 200)
        pending = self.issue()
        self.assertEqual((pending.series_number, pending.series_slot), (2, 5))
        fresh = self.issue(restart=True)
        self.assertEqual((fresh.series_number, fresh.series_slot), (3, 1))
        self.assertEqual(self.complete(pending, 0).status_code, 409)
        saved = self.complete(fresh, 20_000_000).json()
        self.assertEqual(saved["series"]["completed"], 1)
        self.assertEqual(saved["best_label"], "400 мс")
        self.assertEqual(contest.lights_out_attempts.filter(series_number=2, series_abandoned=True).count(), 5)
        with patch("league.lights_out.timezone.now", return_value=self.event.deadline):
            self.assertEqual(freeze(contest).standings[0]["score"], 40_000_000)

    def test_timing_panel_restores_each_slot_and_distinguishes_penalties(self):
        self.assign("publish")
        self.clock = timezone.now()
        self.assertContains(self.get_game(), "data-series-slot", count=5)
        self.complete(self.issue(), 18_340_002)
        self.complete(self.issue(), None, self.clock + timedelta(seconds=1))
        saved = self.complete(self.issue(), 100_000_000)
        slots = saved.json()["series"]["slots"]
        self.assertEqual(slots, [
            {"state": "done", "label": "183,40002"},
            {"state": "penalty", "label": "1000"},
            {"state": "done", "label": "1000"},
            {"state": "next", "label": "—"},
            {"state": "empty", "label": "—"},
        ])
        page = self.get_game()
        self.assertEqual(page.context["series"]["slots"], slots)
        self.assertContains(page, "Штраф", count=1)
        self.assertContains(page, "183,40002")

    def test_deadline_counts_an_issued_slot_but_not_an_unused_one(self):
        contest = self.assign("publish")
        self.clock = timezone.now()
        for user in [self.rival, self.player]:
            self.client.force_login(user)
            for _ in range(4):
                self.assertEqual(self.complete(self.issue(), 20_000_000).status_code, 200)
        self.clock = self.event.deadline - timedelta(seconds=2)
        self.issue()  # Counts even though there is no finish request before the deadline.
        with patch("league.lights_out.timezone.now", return_value=self.event.deadline):
            frozen = freeze(contest)
            self.assertEqual(frozen.total_attempts, 9)
            self.assertEqual([(r["user_id"], r["score"]) for r in frozen.standings], [(self.player.pk, 36_000_000)])

    def test_owner_timing_pause_and_deadline_are_enforced(self):
        contest = self.assign("publish")
        self.clock = timezone.now()
        bad = self.issue()
        self.client.force_login(self.rival)
        self.assertEqual(self.complete(bad, 100).status_code, 404)
        self.client.force_login(self.player)
        self.assertEqual(self.complete(bad, 100, bad.started_at + timedelta(seconds=1)).status_code, 400)
        self.assertEqual(self.complete(bad, 100).status_code, 409)
        self.clock += timedelta(seconds=26)
        paused = self.issue()
        ArcadeSettings.objects.filter(pk=1).update(public_enabled=False)
        self.assertEqual(self.complete(paused, 100).status_code, 409)
        ArcadeSettings.objects.filter(pk=1).update(public_enabled=True)
        self.clock += timedelta(seconds=26)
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
        self.clock = timezone.now()
        mates = [self.rival] + [User.objects.create_user(f"league-racer-{i}") for i in range(5)]
        self.make_league("Моя линия старта", self.player, *mates)
        outsider = User.objects.create_user("outside-racer")
        finished = self.clock
        for slot in range(1, 6):
            LightsOutAttempt.objects.create(user=outsider, competition=contest, score=0,
                finished_at=finished, hold_ms=500, series_slot=slot)
        LightsOutAttempt.objects.create(user=self.rival, score=1, finished_at=finished, hold_ms=500)  # free play
        for i, mate in enumerate(mates, 1):
            for slot in range(1, 6):
                LightsOutAttempt.objects.create(user=mate, competition=contest, score=i*100,
                    finished_at=finished, hold_ms=500, series_slot=slot)
        self.clock = timezone.now()
        page = self.get_game()
        self.assertContains(page, "Моя линия старта")
        self.assertEqual(page.context["rows"][0]["username"], outsider.username)
        board = page.context["league_board"]
        self.assertEqual([r["username"] for r in board["rows"]], [u.username for u in mates[:5]])
        self.assertEqual(board["rows"][0]["score_label"], "0,001")
        for _ in range(5):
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
