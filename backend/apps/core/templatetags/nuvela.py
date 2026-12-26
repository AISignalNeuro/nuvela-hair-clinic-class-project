"""Template helpers shared by every page (keeps logic out of the templates)."""
from django import template
from django.utils.html import format_html

register = template.Library()

STATUS_CLASSES = {
    "PENDING": "badge-warn",
    "CONFIRMED": "badge-info",
    "COMPLETED": "badge-ok",
    "CANCELED": "badge-muted",
    "NEW": "badge-warn",
    "CONTACTED": "badge-info",
    "CLOSED": "badge-muted",
}


@register.filter
def status_class(status):
    return STATUS_CLASSES.get(str(status), "badge-muted")


@register.filter
def stars(rating):
    """4.6 → ★★★★★ (rounded), with an accessible label."""
    if rating in (None, ""):
        return ""
    value = max(0, min(5, round(float(rating))))
    return format_html('<span class="stars" aria-label="{} out of 5">{}<span class="stars-off">{}</span></span>', round(float(rating), 1), "★" * value, "★" * (5 - value))


@register.filter
def tr(obj, locale):
    """{{ service|tr:content_locale }} → best translation row."""
    return obj.tr(locale) if obj is not None and hasattr(obj, "tr") else None


@register.simple_tag(takes_context=True)
def query(context, **params):
    """Current query string with some parameters replaced (keeps filters while paginating)."""
    request = context["request"]
    data = request.GET.copy()
    for key, value in params.items():
        if value in (None, ""):
            data.pop(key, None)
        else:
            data[key] = value
    return "?" + data.urlencode() if data else "?"


@register.simple_tag(takes_context=True)
def page_url(context, param, number):
    """Link to another page of a paginated list, keeping the other GET parameters."""
    data = context["request"].GET.copy()
    data[param] = number
    return "?" + data.urlencode()


@register.inclusion_tag("partials/_avatar.html")
def avatar(initials, hue=180, size="md"):
    return {"initials": initials, "hue": hue, "size": size}


@register.filter
def money(value, currency="EUR"):
    if value in (None, ""):
        return ""
    symbol = {"EUR": "€", "USD": "$", "GBP": "£"}.get(currency, currency + " ")
    return f"{symbol}{int(value):,}"


@register.filter
def get_item(mapping, key):
    return mapping.get(key) if hasattr(mapping, "get") else None
