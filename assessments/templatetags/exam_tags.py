from django import template
import re

register = template.Library()


@register.filter
def option_text(question, letter):
    if letter not in {"A", "B", "C", "D"}:
        return ""
    return question.option_text(letter)


@register.filter
def get_item(mapping, key):
    return mapping.get(key)


@register.filter
def plain_markdown(value):
    text = str(value or "").replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"\\[ \t]*\n", "\n", text)
    text = re.sub(r"(?m)^\s{0,3}#{1,6}[ \t]+", "", text)
    text = re.sub(
        r"\*\*(.+?)\*\*|__(.+?)__",
        lambda match: match.group(1) or match.group(2),
        text,
    )
    text = re.sub(r"(?m)^\s*[-+*]\s+", "• ", text)
    text = re.sub(r"(?m)^\s*\d+[.)]\s+", "• ", text)
    text = re.sub(r"`+([^`]+)`+", r"\1", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()
