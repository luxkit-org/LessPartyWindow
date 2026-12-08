# Released under the MIT License. See LICENSE for details.

from __future__ import annotations

import json
import os
import re
from typing import Any, Dict

import _babase
import babase

_API_BASE_URL = os.environ.get("LUX_API_URL", "https://regional.luxkit.net")
CONVERTER_API_URL = os.environ.get(
    "LUX_IMAGE_CONVERTER_URL",
    _API_BASE_URL + "/image/convert",
)

LUX_WEB_URL = os.environ.get(
    "LUX_WEB_URL",
    "https://www.luxkit.net",
)

DISCORD_INVITE_URL = "https://discord.gg/vKumbmqrVQ"
BUYMEACOFFEE_URL = "https://buymeacoffee.com/danigomezdev"
PAYPAL_URL = "https://paypal.me/danigomezdev"

MAX_REPLAY_SIZE_MB = int(os.environ.get("LUX_MAX_REPLAY_SIZE_MB", "20"))

V2_LOGO = "\ue063"
CREATOR = "\ue043Less"

# Directory paths
MY_DIRECTORY = _babase.env()['python_directory_user'] + "/LessPartyWindow"
PLAYERS_DIRECTORY = os.path.join(MY_DIRECTORY, "players")
USERS_DIRECTORY = os.path.join(MY_DIRECTORY, "users")
REMOTE_DIRECTORY = os.path.join(USERS_DIRECTORY, "remote")
CONFIGS_FILE = os.path.join(MY_DIRECTORY, "configs.json")
CAMERA_FILE = os.path.join(MY_DIRECTORY, "camera.json")
LAST_SERVERS_FILE = os.path.join(MY_DIRECTORY, "lastservers.json")
BLOCKED_SERVERS_FILE = os.path.join(MY_DIRECTORY, "servers_blocked.json")
FRIENDS_FILE = os.path.join(PLAYERS_DIRECTORY, "friends.json")
PLAYERINFO_FILE = os.path.join(PLAYERS_DIRECTORY, "playerinfo.json")
CHATS_DIRECTORY = os.path.join(MY_DIRECTORY, "chats")
CHATS_JSON_FILE = os.path.join(CHATS_DIRECTORY, "chats.json")
DM_MSGS_FILE = os.path.join(REMOTE_DIRECTORY, "msgs.json")
CHATGLOBAL_BLACKLIST_FILE = os.path.join(REMOTE_DIRECTORY, "blacklist.json")
WORD_CENSORING_DIRECTORY = os.path.join(MY_DIRECTORY, "WordCensoring")
FRIENDS_CACHE_FILE = os.path.join(REMOTE_DIRECTORY, "friends_cache.json")
QUICK_RESPONDS_FILE = os.path.join(MY_DIRECTORY, "quick_responds.txt")
SERVERMANAGER_FILE = os.path.join(MY_DIRECTORY, "commands.json")
SERVERMANAGER_PLAYER_IDS_FILE = os.path.join(MY_DIRECTORY, "player_ids.json")
MEDIA_DIRECTORY = os.path.join(MY_DIRECTORY, "media")
REPLAYS_DIRECTORY = os.path.join(MY_DIRECTORY, "replays")
REMOTE_REPLAYS_DIRECTORY = os.path.join(REPLAYS_DIRECTORY, "remote")
AUTO_REPLAYS_DIRECTORY = os.path.join(REPLAYS_DIRECTORY, "auto")
AUTORESPOND_DIRECTORY = os.path.join(MY_DIRECTORY, "autorespond")
BOTS_FILE = os.path.join(MY_DIRECTORY, "bots.json")
AUTORESPOND_FILE = os.path.join(AUTORESPOND_DIRECTORY, "autorespond.json")

# Config key names
CFG_NAME_PREFFERED_LANG = 'Less Finder Language'
CFG_NAME_FILTER_ACCOUNT = 'Acounts Filter'
CFG_NAME_COLOR_BACKGROUND = 'COLOR BACKGROUND'
CFG_NAME_COLOR_SECONDARY = 'COLOR SECONDARY'
CFG_NAME_COLOR_TERTIARY = 'COLOR TERTIARY'
CFG_NAME_COLOR_PRIMARY = 'COLOR PRIMARY'
CFG_NAME_COLOR_ACCENT = 'COLOR ACCENT'
CFG_NAME_COLOR_BUTTON = 'COLOR BUTTON'
CFG_NAME_USE_THEME = 'USE THEME'
CFG_NAME_THEME_MODE = 'THEME MODE'
CFG_NAME_UI_SCALE = 'UI Scale'

# Chat viewer config key names
CFG_NAME_CHAT_VIEWER_TYPE = 'Chats Name Viewer'
CFG_NAME_CHAT_VIEWER_SHOW_CID = 'Show Client ID'
CFG_NAME_GLOBAL_GATHER = 'Global Gather Modified'
CFG_NAME_PLAYER_FINDER_MODE = 'Player Finder Mode'
CFG_NAME_CAMERA_AUTO_RESTORE = 'Camera Auto Restore'
CFG_NAME_CAMERA_LAST_USED = 'Camera Last Used'
CFG_NAME_MAX_RECENT_SERVERS = 'Max Recent Servers'
CFG_NAME_AUTO_REPLAY_ENABLED = 'Auto Replay Enabled'
CFG_NAME_MAX_AUTO_REPLAYS = 'Max Auto Replays'
CFG_NAME_SHOW_CHANGELOG_ON_UPDATE = 'Show Changelog On Update'
CFG_NAME_GATHER_CUSTOM_FILTERS = 'Gather Custom Filters'
CFG_NAME_TINT_COLOR = 'Map Tint Color'
CFG_NAME_TINT_DISCO = 'Map Tint Disco'
CFG_NAME_TINT_DISCO_INGAME = 'Map Tint Disco In Game'
CFG_NAME_TINT_DISCO_SPEED = 'Map Tint Disco Speed'
CFG_NAME_PING_MSG_FORMAT = 'Ping Message Format'
CFG_NAME_PING_ALL_COMMAND = 'Ping All Command'
PING_ALL_COMMAND_DEFAULT = '/ping all'
CFG_NAME_MAX_CHAT_LOGS = 'Max Chat Logs'
CFG_NAME_MAX_VISIBLE_CHAT_MESSAGES = 'Max Visible Chat Messages'
CFG_NAME_MAX_PLAYERINFO = 'Max Player Info'
CFG_NAME_CHAT_COLOR_INTENSITY = 'Chat Color Intensity'
CFG_NAME_IMAGE_RESOLUTION = 'Image Resolution'
CFG_NAME_DM_NOTIFICATION_TYPE = 'DM Notification Type'
CFG_NAME_DM_NOTIFICATION_POSITION = 'DM Notification Position'
CFG_NAME_DM_NOTIFICATION_SOUND = 'DM Notification Sound'
CFG_NAME_DM_MSG_FORMAT = 'DM Message Format'
DM_MSG_FORMAT_DEFAULT = '/msg {} '
CFG_NAME_PARTY_NOTIFICATION_TYPE = 'Party Notification Type'
CFG_NAME_PARTY_NOTIFICATION_POSITION = 'Party Notification Position'
CFG_NAME_PARTY_NOTIFICATION_SOUND = 'Party Notification Sound'

# Non-translatable display names for the selectable notification sounds.
# Empty string = keep the game's default notification sound.
NOTIFICATION_SOUND_ORDER = [
    'discord_notification',
    'notification_1',
    'notification_2',
    'notification_3',
    'notification_5',
]
NOTIFICATION_SOUND_NAMES = {
    'discord_notification': 'Discord',
    'notification_1': 'Universfield',
    'notification_2': 'Soundreality',
    'notification_3': 'Pixabay',
    'notification_5': 'Freesound',
}
CFG_NAME_GLOBAL_CHAT_NOTIFY = 'Global Chat Notify'
CFG_NAME_SAVE_CHAT_TEXT = 'Save Chat Text'
CFG_NAME_ROSTER_ACCOUNT_BUTTON = 'Roster Account Button'
CFG_NAME_JOIN_NOTIFICATIONS = 'Show Join Notifications'
CFG_NAME_ROSTER_HIDDEN = 'lparty.roster_hidden'
CFG_NAME_SERVER_MANAGER_ENABLED = 'Server Manager Enabled'
CFG_NAME_SERVER_MANAGER_SEND_DIRECTLY = 'Server Manager Send Commands Directly'
CFG_NAME_USE_AUTORESPONDER = 'Use Autoresponder'
CFG_NAME_BUTTON_DEFAULT = 'Button Default'
CFG_NAME_SHOW_PING_BUTTON = 'Show Ping Button'
CFG_NAME_SHOW_IP_BUTTON = 'Show IP Button'
CFG_NAME_SHOW_CHAT_VIEW_BUTTON = 'Show Chat View Button'
CFG_NAME_SHOW_PROFILE_BUTTON = 'Show Profile Button'
CFG_NAME_SHOW_GATHER_BUTTON = 'Show Gather Button'
CFG_NAME_SHOW_SEARCH_BUTTON = 'Show Search Button'
CFG_NAME_SHOW_CHATS_BUTTON = 'Show Chats Button'
CFG_NAME_SHOW_FRIENDS_BUTTON = 'Show Friends Button'
CFG_NAME_SHOW_ACHIEVEMENTS_BUTTON = 'Show Achievements Button'
CFG_NAME_SHOW_CAMERA_BUTTON = 'Show Camera Button'
CFG_NAME_SHOW_TRANSLATE_BUTTON = 'Show Translate Button'
CFG_NAME_SHOW_NAV_MESSAGES = 'Show Nav Messages'
CFG_NAME_CHAT_MUTED = 'lparty.chat_muted'
CFG_NAME_DM_GLOBAL_MUTED = 'DM Global Muted'
CFG_NAME_DM_CENSOR_ENABLED = 'DM Censor Enabled'
CFG_NAME_WORD_CENSOR_ENABLED = 'Word Censor Enabled'
CFG_NAME_WORD_CENSOR_LEVEL = 'Word Censor Level'
CFG_NAME_WORD_CENSOR_STRATEGY = 'Word Censor Strategy'

CHAT_VIEW_TYPE_PROFILE = 'profile'
CHAT_VIEW_TYPE_ACCOUNT = 'account'
CHAT_VIEW_TYPE_MULTI = 'multi'

# Translation config key names
CFG_NAME_TRANSLATE_SOURCE_TEXT_FIELD = 'Translate TextField Source'
CFG_NAME_TRANSLATE_DESTINATION_TEXT_FIELD = 'Translate TextField Destination'
CFG_NAME_TRANSLATE_SOURCE_OTHER = 'Translate Other Text Source'
CFG_NAME_TRANSLATE_DESTINATION_OTHER = 'Translate Other Text Destination'
CFG_NAME_TRANSLATE_PREFERRED_MACHINE = 'Preffered Translate Machine'

JSONS_DEFAULT_INDENT_FILE = 1

# Screen message colors
COLOR_SCREENCMD_NORMAL = (1.0, 0.65, 0.8)
COLOR_SCREENCMD_ERROR = (1.0, 0.20, 0.0)

# Character name to game character ID mappings
CHARACTER_MAP: Dict[str, str] = {
    'Frosty': 'frosty', 'Taobao Mascot': 'ali', 'Kronk': 'kronk',
    'Zoe': 'zoe', 'Bernard': 'bear', 'Wizard': 'wizard',
    'Snake Shadow': 'ninja', 'Bones': 'bones', 'Cyborg': 'cyborg',
    'Penguin': 'penguin', 'Pixie': 'pixie', 'B-9000': 'cyborg',
    'Santa Claus': 'santa', 'Spaz': 'neoSpaz', 'Grumbledorf': 'wizard',
    'Pascal': 'jack', 'Jack Morgan': 'jack', 'Easter Bunny': 'bunny',
    'Agent Johnson': 'agent', 'Mel': 'mel', 'Pixel': 'pixie',
}

CHAR_API_ID_MAP: Dict[str, str] = {
    'spaz': 'neoSpaz', 'kronk': 'kronk', 'zoe': 'zoe',
    'jackmorgan': 'jack', 'mel': 'mel', 'snakeshadow': 'ninja',
    'bones': 'bones', 'bernard': 'bear', 'agent': 'agent',
    'pixel': 'pixie', 'wizard': 'wizard', 'cyborg': 'cyborg',
    'easterbunny': 'bunny', 'frosty': 'frosty', 'pascal': 'penguin',
    'zola': 'assassin', 'taobaomascot': 'ali', 'oldlady': 'oldLady',
}


def special_char(char: Any) -> str:
    """Return the display string of a SpecialChar across engine versions."""
    if isinstance(char, str):
        return char
    value = getattr(char, 'value', None)
    if isinstance(value, str):
        return value
    legacy = getattr(babase, 'charstr', None)
    if legacy is not None:
        return legacy(char)
    return str(char)


def resolve_character_key(char_name: str) -> str:
    """Return the game character ID for a display or API character name."""
    char_lower = char_name.lower()
    char_key = CHAR_API_ID_MAP.get(char_lower) or CHARACTER_MAP.get(char_name)
    if not char_key:
        for k, v in CHARACTER_MAP.items():
            if k.lower() == char_lower:
                char_key = v
                break
    return char_key or 'neoSpaz'


def extract_account_icon_data(
    account: dict,
    char_key: str = 'active_character',
    color_key: str = 'active_color',
    highlight_key: str = 'active_highlight',
) -> dict:
    """Return {char_key, color, highlight} from an account-like dict."""
    char = account.get(char_key) or 'spaz'
    raw_color = account.get(color_key)
    raw_highlight = account.get(highlight_key)
    if isinstance(raw_color, str):
        try:
            raw_color = json.loads(raw_color)
        except Exception:
            raw_color = None
    if isinstance(raw_highlight, str):
        try:
            raw_highlight = json.loads(raw_highlight)
        except Exception:
            raw_highlight = None
    color = tuple((raw_color or [1, 1, 1])[:3])
    highlight = tuple((raw_highlight or [1, 1, 1])[:3])
    return {
        'char_key': resolve_character_key(char),
        'color': color,
        'highlight': highlight,
    }


default_lparty_config: Dict[str, Any] = {
    CFG_NAME_PREFFERED_LANG: '',
    CFG_NAME_FILTER_ACCOUNT: 'all',
    CFG_NAME_COLOR_BACKGROUND: (0.11203703703703692, 0.0, 0.3055555555555556),
    CFG_NAME_COLOR_SECONDARY: (0.662574074074074, 0.62, 0.7361111111111112),
    CFG_NAME_COLOR_TERTIARY: (0.4849814814814814, 0.42, 0.5972222222222222),
    CFG_NAME_COLOR_PRIMARY: (0.8934444444444445, 0.88, 0.9166666666666666),
    CFG_NAME_COLOR_ACCENT: (0.28055555555555517, 0.0, 1.0),
    CFG_NAME_COLOR_BUTTON: (0.19203703703703692, 0.08, 0.3855555555555556),
    CFG_NAME_USE_THEME: True,
    CFG_NAME_THEME_MODE: 0,
    CFG_NAME_UI_SCALE: '',
    CFG_NAME_TRANSLATE_SOURCE_TEXT_FIELD: 'auto',
    CFG_NAME_TRANSLATE_DESTINATION_TEXT_FIELD: 'en',
    CFG_NAME_TRANSLATE_SOURCE_OTHER: 'auto',
    CFG_NAME_TRANSLATE_DESTINATION_OTHER: 'en',
    CFG_NAME_TRANSLATE_PREFERRED_MACHINE: 'api',
    CFG_NAME_CHAT_VIEWER_TYPE: CHAT_VIEW_TYPE_MULTI,
    CFG_NAME_CHAT_VIEWER_SHOW_CID: False,
    CFG_NAME_GLOBAL_GATHER: True,
    CFG_NAME_PLAYER_FINDER_MODE: 'friends',
    CFG_NAME_CAMERA_AUTO_RESTORE: True,
    CFG_NAME_CAMERA_LAST_USED: None,
    CFG_NAME_MAX_RECENT_SERVERS: 5,
    CFG_NAME_AUTO_REPLAY_ENABLED: False,
    CFG_NAME_MAX_AUTO_REPLAYS: 5,
    CFG_NAME_SHOW_CHANGELOG_ON_UPDATE: True,
    CFG_NAME_GATHER_CUSTOM_FILTERS: [],
    CFG_NAME_TINT_COLOR: (1.0, 1.0, 1.0),
    CFG_NAME_TINT_DISCO: False,
    CFG_NAME_TINT_DISCO_INGAME: False,
    CFG_NAME_TINT_DISCO_SPEED: 1.0,
    CFG_NAME_PING_MSG_FORMAT: 'My Ping {}ms',
    CFG_NAME_PING_ALL_COMMAND: PING_ALL_COMMAND_DEFAULT,
    CFG_NAME_MAX_CHAT_LOGS: 100,
    CFG_NAME_MAX_VISIBLE_CHAT_MESSAGES: 25,
    CFG_NAME_MAX_PLAYERINFO: 1000,
    CFG_NAME_CHAT_COLOR_INTENSITY: 'strong',
    CFG_NAME_IMAGE_RESOLUTION: '35',
    CFG_NAME_DM_NOTIFICATION_TYPE: 'transparent',
    CFG_NAME_DM_NOTIFICATION_POSITION: 'top-left',
    CFG_NAME_DM_NOTIFICATION_SOUND: '',
    CFG_NAME_DM_MSG_FORMAT: DM_MSG_FORMAT_DEFAULT,
    CFG_NAME_PARTY_NOTIFICATION_TYPE: 'default',
    CFG_NAME_PARTY_NOTIFICATION_POSITION: 'top-right',
    CFG_NAME_PARTY_NOTIFICATION_SOUND: '',
    CFG_NAME_GLOBAL_CHAT_NOTIFY: False,
    CFG_NAME_JOIN_NOTIFICATIONS: True,
    CFG_NAME_ROSTER_ACCOUNT_BUTTON: False,
    CFG_NAME_SERVER_MANAGER_ENABLED: False,
    CFG_NAME_SERVER_MANAGER_SEND_DIRECTLY: False,
    CFG_NAME_USE_AUTORESPONDER: False,
    CFG_NAME_BUTTON_DEFAULT: True,
    CFG_NAME_SHOW_PING_BUTTON: True,
    CFG_NAME_SHOW_IP_BUTTON: True,
    CFG_NAME_SHOW_CHAT_VIEW_BUTTON: True,
    CFG_NAME_SHOW_PROFILE_BUTTON: True,
    CFG_NAME_SHOW_GATHER_BUTTON: True,
    CFG_NAME_SHOW_SEARCH_BUTTON: True,
    CFG_NAME_SHOW_CHATS_BUTTON: True,
    CFG_NAME_SHOW_FRIENDS_BUTTON: True,
    CFG_NAME_SHOW_ACHIEVEMENTS_BUTTON: False,
    CFG_NAME_SHOW_CAMERA_BUTTON: True,
    CFG_NAME_SHOW_TRANSLATE_BUTTON: False,
    CFG_NAME_SHOW_NAV_MESSAGES: True,
    CFG_NAME_DM_GLOBAL_MUTED: False,
    CFG_NAME_DM_CENSOR_ENABLED: False,
    CFG_NAME_WORD_CENSOR_ENABLED: False,
    CFG_NAME_WORD_CENSOR_LEVEL: 'normal',
    CFG_NAME_WORD_CENSOR_STRATEGY: 'full',
}


INVALID_KEY_TEXT = '[{0}]'

# In 1.8 it is solved in theory - all true...
DEFAULT_LANGUAGES_DICT: Dict[str, dict] = {
    'es': {'name': 'Español', 'pc_compatible': True},
    'en': {'name': 'English', 'pc_compatible': True},
    'pt': {'name': 'Português', 'pc_compatible': True},
    'ru': {'name': 'Русский', 'pc_compatible': True},
    'hi': {'name': 'हिन्दी', 'pc_compatible': True},
    'ml': {'name': 'മലയാളം', 'pc_compatible': True},
    'id': {'name': 'Bahasa Indonesia', 'pc_compatible': True},
}

DEFAULT_AVAILABLE_LANG_LIST = [
    info['name'] for info in DEFAULT_LANGUAGES_DICT.values()
]
DEFAULT_AVAILABLE_LANG_ID_LIST = list(DEFAULT_LANGUAGES_DICT.keys())


def get_language_name(lang_id: str) -> str:
    return DEFAULT_LANGUAGES_DICT.get(lang_id, {}).get('name', 'English')


def get_language_names_dict() -> dict:
    return {
        lang_id: info['name']
        for lang_id, info in DEFAULT_LANGUAGES_DICT.items()
    }


def sanitize_replay_name(name: str) -> str:
    """Make a server name safe for a filesystem replay filename.

    - strips leading/trailing whitespace
    - removes characters that are not alphanumeric, dot, dash, or underscore
    - collapses internal whitespace and converts it to '_'
    - limits length to 32 characters
    """
    name = (name or '').strip()
    name = re.sub(r'\s+', '_', name)
    name = re.sub(r'[^A-Za-z0-9._\-]', '', name)
    return name[:32]