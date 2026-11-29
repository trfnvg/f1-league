from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("league", "0078_lights_out_repeat_series")]

    operations = [
        migrations.AddField(
            model_name="lightsoutattempt",
            name="series_abandoned",
            field=models.BooleanField(default=False, editable=False),
        ),
    ]
