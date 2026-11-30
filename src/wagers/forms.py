from django import forms
from django.conf import settings


class WagerForm(forms.Form):
    stake_amount = forms.IntegerField(
        min_value=settings.WAGER_MIN_STAKE,
        max_value=settings.WAGER_MAX_STAKE,
        label="Stake coins",
        widget=forms.NumberInput(attrs={"step": 1}),
    )
