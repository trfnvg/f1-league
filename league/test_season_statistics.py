from datetime import timedelta

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import (
    Event, League, LeagueMembership, LeagueSeason, LeagueSeasonEntry, Prediction, Result, Score, Season,
)
from .season_statistics import collect


class SeasonStatisticsTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser("operator")
        self.alice, self.bob = (User.objects.create_user(name) for name in ("Alice", "Bob"))
        self.test_racer = User.objects.create_user("test_123")
        self.now = timezone.now()
        self.start = self.stage(1, "bahrain")
        self.second = self.stage(2, "melbourne")
        self.finale = self.stage(3, "yas-marina", future=True)
        self.draft = self.stage(4, "madrid", scored=False)
        season, _ = Season.objects.get_or_create(year=2026)
        league = League.objects.create(name="Fastlap Main", owner=self.admin, legacy_key="original-friends")
        self.season = LeagueSeason.objects.create(league=league, season=season, start_event=self.start, is_legacy=True)
        for user in (self.alice, self.bob, self.test_racer):
            member = LeagueMembership.objects.create(league=league, user=user)
            LeagueSeasonEntry.objects.create(league_season=self.season, membership=member, first_event=self.start)
        self.url = reverse("admin:league_season_statistics")

    def stage(self, round_number, circuit, *, future=False, scored=True):
        event = Event.objects.create(season_year=2026, round_number=round_number, name=circuit, circuit=circuit,
            deadline=self.now-timedelta(days=2), race_datetime=self.now+timedelta(days=1 if future else -1),
            status=Event.Status.SCORED if scored else Event.Status.LOCKED)
        Result.objects.create(event=event, p1="leclerc", p2="hamilton", p3="norris", pole="leclerc",
                              safety_car_count=1, dnf_count=3, published_at=self.now)
        return event

    def score(self, user, event, points, *, p1="leclerc", p2="", crazy="", breakdown=None):
        prediction = Prediction.objects.create(event=event, user=user, p1=p1, p2=p2, crazy_prediction=crazy,
                                               safety_car_count=1, dnf_count=3)
        Prediction.objects.filter(pk=prediction.pk).update(created_at=event.deadline-timedelta(hours=1))
        return Score.objects.create(event=event, user=user, points=points, breakdown=breakdown or {})

    @staticmethod
    def values(report, section):
        return {m["id"]: m["value"] for s in report["sections"] if s["id"] == section for m in s["metrics"]}

    def test_scoped_report_counts_exactness_partial_points_and_joint_winners(self):
        self.score(self.alice, self.start, 18, p1="hamilton", crazy="Двойной подиум Ferrari",
            breakdown={"P1 (Top-3)": 3, "Safety Car Count": 5, "DNF Count": 5, "Crazy Prediction": 5})
        self.score(self.bob, self.start, 18, breakdown={"P1": 10, "Safety Car Count": 5, "DNF Count": 5, "Дуэль": -2})
        self.score(self.bob, self.second, 20, breakdown={"P1": 10, "Safety Car Count": 5, "DNF Count": 5})
        for user, event in [(self.test_racer, self.start), (self.alice, self.finale), (self.alice, self.draft)]:
            self.score(user, event, 100)
        result = collect()
        overview = self.values(result, "overview")
        self.assertEqual((overview["completed"], overview["participants"], overview["predictions"], overview["correct"]),
                         (2, 2, 10, 9))
        self.assertEqual((overview["points"], overview["prediction_points"], overview["maximum"]), (56, 58, 65))
        battle = self.values(result, "battle")
        self.assertEqual(battle["min_gap"][0]["gap"], 0)
        self.assertEqual(battle["min_gap"][0]["leaders"], ["Alice", "Bob"])
        self.assertEqual(battle["leader_changes"], 1)
        self.assertEqual(self.values(result, "crazy")["all_credited"][0]["text"], "Двойной подиум Ferrari")
        self.assertEqual(self.values(result, "ferrari")["wins"]["correct"], 2)
        self.assertEqual(self.values(result, "fun")["partial_points"], [{"player": "Alice", "points": 3}])
        self.assertEqual(len(collect(include_finale=True)["rounds"]), 2)  # Scored early, but the race is in the future.
        Event.objects.filter(pk=self.finale.pk).update(race_datetime=self.now-timedelta(hours=1))
        self.assertEqual(len(collect(include_finale=True)["rounds"]), 3)
        self.assertEqual(len(collect()["rounds"]), 2)

    def test_admin_page_and_both_exports_are_private(self):
        self.assertEqual(self.client.get(self.url).status_code, 302)
        self.client.force_login(User.objects.create_user("limited-staff", is_staff=True))
        self.assertEqual(self.client.get(self.url+"?format=json").status_code, 403)
        self.client.force_login(self.admin)
        self.score(self.alice, self.start, 20, breakdown={"P1": 10, "Safety Car Count": 5, "DNF Count": 5})
        self.assertContains(self.client.get(reverse("admin:league_event_changelist")), "Статистика сезона 2026")
        self.assertContains(self.client.get(self.url), "Скачать TXT")
        txt = self.client.get(self.url+"?format=txt")
        self.assertContains(txt, "ИТОГИ СЕЗОНА 2026")
        self.assertEqual(txt["Content-Type"], "text/plain; charset=utf-8")
        self.assertIn("fastlap_season_2026_statistics.txt", txt["Content-Disposition"])
        json = self.client.get(self.url+"?format=json")
        self.assertEqual(len(json.json()["sections"]), 8)
        self.assertFalse(json.json()["include_finale"])
        self.assertIn("fastlap_season_2026_statistics.json", json["Content-Disposition"])
        self.assertEqual(Score.objects.count(), 1)
        self.assertEqual(self.client.post(self.url).status_code, 405)

    def test_crazy_archive_includes_uncredited_and_pending_with_filters(self):
        url = reverse("admin:league_season_crazy")
        self.score(self.alice, self.start, 5, crazy="Двойной подиум\nНа дождевых шинах",
                   breakdown={"Crazy Prediction": 5})
        self.score(self.bob, self.start, 0, crazy="Трактор Ferrari <script>")
        self.score(self.alice, self.finale, 0, crazy="Финал ещё впереди")
        self.score(self.test_racer, self.start, 5, crazy="Технический тест")
        self.score(self.alice, self.second, 0, crazy="  ")
        self.assertEqual(self.client.get(url).status_code, 302)
        self.client.force_login(User.objects.create_user("test-staff", is_staff=True))
        self.assertEqual(self.client.get(url+"?format=txt").status_code, 403)
        self.client.force_login(self.admin)
        self.assertContains(self.client.get(self.url), "Все Crazy Predictions")
        page = self.client.get(url)
        self.assertContains(page, "Найдено: 3")
        self.assertContains(page, "Этап ещё не рассчитан")
        self.assertContains(page, "Трактор Ferrari &lt;script&gt;")
        self.assertNotContains(page, "Технический тест")
        filtered = self.client.get(url, {"q": "ТРАКТОР", "status": "uncredited", "format": "txt"})
        self.assertContains(filtered, "Трактор Ferrari <script>")
        self.assertNotContains(filtered, "Двойной подиум")
        self.assertIn("fastlap_crazy_predictions_2026.txt", filtered["Content-Disposition"])
        self.assertEqual(self.client.post(url).status_code, 405)
