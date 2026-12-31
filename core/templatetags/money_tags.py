"""Template filter for money values: ``{{ amount|money }}`` -> ``6,700.79``."""
from django import template

from core.money import format_money

register = template.Library()


@register.filter(name="money")
def money_filter(value):
    return format_money(value)
