from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("league", "0075_release_lights_out")]

    operations = [
        migrations.AddField(
            model_name="lightsoutattempt",
            name="series_slot",
            field=models.PositiveSmallIntegerField(blank=True, editable=False, null=True),
        ),
        migrations.AddConstraint(
            model_name="lightsoutattempt",
            constraint=models.UniqueConstraint(fields=("competition", "user", "series_slot"), name="lights_unique_series_slot"),
        ),
        migrations.AddConstraint(
            model_name="lightsoutattempt",
            constraint=models.CheckConstraint(
                condition=models.Q(series_slot__isnull=True) |
                models.Q(series_slot__gte=1, series_slot__lte=5),
                name="lights_valid_series_slot",
            ),
        ),
    ]
