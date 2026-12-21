"""Supported standard Azure voices, with the default first for each language."""
import re

LANGUAGES = {
    "en": {
        "name": "English", "locale": "en-US", "letters": "[a-zA-Z]",
        "voices": [
            "Jenny", "Amber", "Ana", "Andrew", "Aria", "Ashley", "Ava", "Brandon",
            "Brian", "Christopher", "Cora", "Davis", "Elizabeth", "Emma", "Eric",
            "Guy", "Jacob", "Jane", "Jason", "Kai", "Luna", "Michelle", "Monica",
            "Nancy", "Roger", "Sara", "Steffan", "Tony",
        ],
    },
    "hy": {
        "name": "Armenian", "locale": "hy-AM", "letters": "[Ա-Ֆա-և]",
        "voices": ["Anahit", "Hayk"],
    },
    "ru": {
        "name": "Russian", "locale": "ru-RU", "letters": "[А-Яа-яЁё]",
        "voices": ["Svetlana", "Dariya", "Dmitry"],
    },
}


def detect_language(text):
    # Ties follow catalog order. Digits and punctuation alone default to English.
    return max(LANGUAGES, key=lambda code: len(re.findall(LANGUAGES[code]["letters"], text)))


def voices_for(language):
    info = LANGUAGES[language]
    return {name: f"{info['locale']}-{name}Neural" for name in info["voices"]}


def select_voice(text, language="auto", voice=None):
    if language == "auto":
        language = detect_language(text)
    if language not in LANGUAGES:
        raise ValueError("Choose auto, en, hy or ru.")
    for name, identifier in voices_for(language).items():
        if voice is None or voice.casefold() in (name.casefold(), identifier.casefold()):
            return identifier
    raise ValueError(f"Invalid voice for {language}. See --list-voices {language}.")
