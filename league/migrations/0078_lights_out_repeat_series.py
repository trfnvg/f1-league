from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("league", "0077_lights_out_attempt_penalty")]

    operations = [
        migrations.AddField(
            model_name="lightsoutattempt",
            name="series_number",
            field=models.PositiveIntegerField(default=1, editable=False),
        ),
        migrations.RemoveConstraint(model_name="lightsoutattempt", name="lights_unique_series_slot"),
        migrations.AddConstraint(
            model_name="lightsoutattempt",
            constraint=models.UniqueConstraint(
                fields=("competition", "user", "series_number", "series_slot"),
                name="lights_unique_numbered_slot",
            ),
        ),
    ]
