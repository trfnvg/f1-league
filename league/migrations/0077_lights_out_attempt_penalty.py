from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("league", "0076_lights_out_series")]

    operations = [
        migrations.AddField(
            model_name="lightsoutattempt",
            name="is_penalty",
            field=models.BooleanField(default=False, editable=False),
        ),
    ]
