"""Fog Roulette - the main window class, put together from the mixins in this package.

What this file is responsible for
    This file defines FogRoulette, the one main window of the app. The entry script
    fog_roulette.py creates a single FogRoulette() and runs its main loop. This class decides
    the start-up order, builds the main screen and closes the app cleanly.

Main parts, in the order they appear
    1. Shortcut properties (cur_list, folder, completed, archived, current). They make
       "the list that is open right now" easy to reach from every other file.
    2. Class settings for the loading window (SPLASH, SPLASH_MIN, SPLASH_TIMEOUT, FADE).
    3. __init__: the start-up, step by step. It sets every attribute the mixins use, reads
       the saved settings, places the window, shows the loading window, builds the screen
       and starts scanning the image folders.
    4. build_search and build_ui: create the widgets of the main screen
       (build_search: the search box above the grid; build_ui also adds the Statistics
       button next to Excluded, the Undo bar and the version number at the bottom right).
    5. The loading flow: set_stage, loading_center, loading_state, loading_ready,
       finish_loading and fade_in.
    6. Closing: on_close and destroy.

Important ideas for newcomers
    * Mixin: a class that only holds methods and is never used on its own. FogRoulette
      inherits from twelve of them (WindowMixin from window.py, StateMixin from state.py,
      GridMixin from grid.py, and so on) plus tk.Tk. So all their methods end up on one
      object. Inside any mixin, `self` is this main window. A method in grid.py can call
      self.save_state() from state.py as if it were defined in the same file.
    * tk.Tk is tkinter's main window. Calling super().__init__() creates the real window.
      Almost nothing that touches the screen (fonts, sizes, styles) works before that call.
    * after(ms, func): asks tkinter to call func once, ms milliseconds later, from its main
      loop. It returns an id that after_cancel() can use to stop it. after_idle(func) runs
      func as soon as tkinter has nothing else to do. The app uses these for animations,
      timers and "do it a moment later" work instead of sleeping, so the window never freezes.
    * PhotoImage (from Pillow's ImageTk): a picture tkinter can draw. Tkinter does NOT keep
      its own Python reference to it. If the last Python variable pointing to a PhotoImage
      goes away, the picture disappears from the screen (it turns blank). That is why the
      code stores them in attributes such as self._stripe, self.thumbs and self.tiles.
    * Threads: the grid pictures are prepared by worker threads (see grid.py). Only the main
      thread may touch tkinter widgets. Tk can even abort the whole program when a window
      object is cleaned up from another thread. destroy() below takes care of this.
    * px(n) (theme.py) turns a size designed for 100 % Windows scaling into real screen
      pixels. theme.SCALE is set in __init__, so px() gives correct values only after that.
"""
import collections
import gc
import time
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk
from PIL import ImageTk
from .config import DEFAULT_WINDOW_SIZE, HINT_TEXT, MAIN_LIST, all_lists
from .version import VERSION
from .theme import ACCENT, ACCENT2, BG, BORDER, CARD, DEFAULT_HEADLINE, DIM, HEAD_COLOR, MUTED, TEXT, font, px
from .graphics import DEFAULT_ICON, gradient_strip
from .images import ImageStore
from .resources import TYPE_KEYS, set_custom_types
from .sound import SoundFx
from .portrait import PortraitView
from .widgets import DotsButton, FitFonts, MeasuredFont, RoundButton, Splash, TitleBar, UndoBar
from . import theme
from .animations import CHOICES
from .gamemodes import ModesMixin
from .games import GamesMixin
from .matchpoint import Matchpoint
from .checkpoint import Checkpoint
from .loadout import Loadout
from .roulette import Roulette
from .window import WindowMixin
from .state import StateMixin
from .grid import GridMixin
from .dialogs import DialogsMixin
from .settings import SettingsMixin
from .locations import LocationsMixin
from .resource_window import ResourceMixin
from .assign import AssignMixin
from .lists import ListsMixin
from .game import GameMixin
from .history import HistoryMixin
from .saves import SavesMixin
from .characters import CharactersMixin


# Every gamemode, in the order of the drop-down; the first one is open at the first start. How to
# add one is explained in gamemodes.py.
GAMEMODES = [Roulette, Matchpoint, Checkpoint, Loadout]


# The mixins are listed before tk.Tk on purpose: Python looks up a method in the classes from
# left to right, so a mixin method wins over a tk.Tk method with the same name.
class FogRoulette(WindowMixin, StateMixin, GridMixin, DialogsMixin, SettingsMixin,
                  LocationsMixin, ResourceMixin, AssignMixin, CharactersMixin, ListsMixin, GameMixin, SavesMixin,
                  HistoryMixin, ModesMixin, GamesMixin, tk.Tk):
    """The Fog Roulette main window: one tk.Tk window plus the methods of all the mixins.

    Created once by fog_roulette.py (and by the tests). Every mixin method runs with `self`
    set to this object, so all shared data lives in the attributes set in __init__.
    """

    # completed / archived (excluded) / current always belong to the list that is open;
    # completed and current also to the open gamemode
    @property
    def cur_list(self):
        """The data dict of the list that is open right now (see config.new_list_data)."""
        return self.lists[self.active_list]

    @property
    def completed(self):
        """The set of completed character ids of the open list in the open gamemode."""
        return self.mode.completed

    @property
    def archived(self):
        """The set of excluded ("archived") character ids of the open list."""
        return self.cur_list["archived"]

    @archived.setter
    def archived(self, value):
        """Replaces the excluded characters of the open list (any iterable becomes a set)."""
        self.cur_list["archived"] = set(value)

    @property
    def current(self):
        """The id of the character selected in the open list in the open gamemode (None when
        nothing is)."""
        return self.mode.current

    @current.setter
    def current(self, value):
        """Sets the selected character of the open list in the open gamemode."""
        self.mode.select(value)

    # These four switches are class attributes, so tests can change them (tests/helpers.py
    # sets SPLASH_MIN = 0 and FADE = False) before creating the window. Splash.tick in
    # widgets.py reads SPLASH_MIN and SPLASH_TIMEOUT.
    SPLASH = True            # show the loading window while the app starts

    SPLASH_MIN = 0.9         # ... for at least this many seconds (smooth start)

    SPLASH_TIMEOUT = 25.0    # ... and never longer than this

    FADE = True              # fade the main window in

    def __init__(self):
        """Starts the app: creates the window, loads the settings and builds everything.

        The order matters. In short:
        1. DPI awareness, then tk.Tk is created (hidden when the loading window is used).
        2. The screen scale (theme.SCALE) is measured, so px() works from here on.
        3. Every attribute is given a starting value (the mixins expect them to exist).
        4. load_look() reads the saved settings; they decide the frame mode and window size.
           The window is placed and the loading window appears.
        5. load_state() reads everything else, the UI is built, the folders are scanned (which starts the picture workers), and the grid is drawn.
        6. Keyboard and mouse bindings are added.
        When the loading window is used, the main window stays hidden until finish_loading().
        """
        # Must happen before the window is created: sharp text on high-DPI screens.
        # SetProcessDpiAwareness(1) = "system DPI aware": Windows then stops stretching the
        # (blurry) window and lets the app draw at the real pixel size. Only exists on
        # Windows 8.1 and newer; elsewhere the import or the call fails and is ignored.
        try:
            from ctypes import windll
            windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
        self.own_taskbar_button()
        # Clean up leftover window objects (for example from an earlier window in the tests)
        # now, on the main thread, before a new Tk exists (see destroy for the reason).
        gc.collect()                         # (see destroy: clean up only on the main thread)
        # The bundled Roboto font must be loaded before Tk starts, so Tk knows the family.
        # The font choice starts at the default each time (load_look below sets the saved one).
        theme.register_bundled_fonts()
        theme.FONT_FAMILY, theme.FONT_BOLD = theme.DEFAULT_FONT_FAMILY, theme.DEFAULT_FONT_BOLD
        super().__init__()
        self.use_splash = bool(self.SPLASH)
        if self.use_splash:
            self.withdraw()                 # stays hidden behind the loading window
        self.splash = None
        # revealed: True once the main window is fully visible (set by finish_loading/fade_in).
        self.revealed = False
        # pending_zoom: a maximize asked for while the window was still hidden (see zoom in
        # window.py); finish_loading applies it once the window is shown.
        self.pending_zoom = None
        self.stage = 0                      # how far the start-up has come (for the loading bar)
        # winfo_fpixels("1i") = screen pixels in one inch. Windows uses 96 per inch at 100 %
        # scaling, so 144 / 96 = 1.5 at 150 %. Never smaller than 1.0. This must come right
        # after super().__init__() and before the first px() call below.
        theme.SCALE = max(1.0, self.winfo_fpixels("1i") / 96.0)

        self.title("Fog Roulette")
        # The smallest allowed size. min() keeps it within small screens; the 80 px leave room
        # for the taskbar and the title bar.
        self.minsize(min(px(1000), self.winfo_screenwidth()),
                     min(px(672), self.winfo_screenheight() - 80))
        self.configure(bg=BG)

        # A dark, thin scrollbar style for ttk.Scrollbar (used by the grid and other windows).
        # The "clam" theme is used because it lets the colours be changed; the native Windows
        # theme ignores them. The layout keeps only the trough and the thumb (no arrow buttons).
        style = ttk.Style(self)
        style.theme_use("clam")
        style.layout("Dark.Vertical.TScrollbar", [
            ("Vertical.Scrollbar.trough", {"sticky": "ns", "children": [
                ("Vertical.Scrollbar.thumb", {"expand": "1", "sticky": "nswe"})]})])
        style.configure("Dark.Vertical.TScrollbar", background=BORDER, troughcolor=BG,
                        bordercolor=BG, lightcolor=BORDER, darkcolor=BORDER,
                        width=px(10), arrowsize=px(10))
        # The thumb gets a lighter colour while the mouse is over it.
        style.map("Dark.Vertical.TScrollbar", background=[("active", DIM)])

        # ---- Starting values for every attribute. The mixin files read and change these, so
        # they must all exist before load_look() and build_ui() run. "None" usually means
        # "that window/widget is not open/built yet". Names ending in _job hold an after() id
        # (a waiting timer) so it can be cancelled; names ending in _refs keep PhotoImages
        # alive (see the module docstring).
        self.folders = []                   # resource locations (folders with character images)
        # Characters are known by their permanent id everywhere (characters.py).
        self.sources = {}                   # character id -> where its image is
        self.folder_files = {}              # location id -> the ids of its characters
        self.alternates = {}                # character id -> [(label, source, shown name, level)]
        self.styles = {}                    # character id -> chosen style label
        self.fit = FitFonts()
        self.store = ImageStore()
        self.thumb_futures = collections.deque()  # (character, future): grid pictures being made in the background
        # The worker threads (created on first use by GridMixin.get_pool) and the timer of
        # GridMixin.pump_thumbs, which picks up their finished pictures.
        self.thumb_pool = None
        self.thumb_job = None
        # Grid pictures to load and how many are done (drives the loading bar).
        self.thumb_total = self.thumb_done = 0
        self.thumb_last = ""                # name of the last grid picture (loading window)
        self.loading_detail = None          # (progress, text) of a finer start-up step
        self.thumb_items = {}               # character -> canvas item of its picture in the grid
        self.loc_map = {}                   # location key -> Location (set by scan_folder)
        self.loc_status = {}                # location key -> error text ('' = fine)
        self.loc_skipped = {}               # location key -> files skipped (wrong name format)
        # Permanent ids (locations.py): canon(location key) -> location id, and back
        self.loc_ids, self.loc_keys = {}, {}
        # Files that are there but could not be read or used at the start; nothing may delete or
        # overwrite them: ids of lists (state.py), {(gamemode, list id): path} (history.py)
        self.lists_kept, self.history_unread = set(), {}
        self.runs_waiting = []              # finished runs whose file could not be written (saves.py)
        # Character ids (characters.py): location id -> saved characters, which locations
        # changed and must be saved, character id -> its location id, images that wait for
        # the same-name question, location id -> characters without an image, the location
        # tags of characters whose name another character also has, the file digits added
        # to a tag when the location alone is not enough, and each location's tag name (all
        # made by find_twins in characters.py).
        self.registry, self.registry_dirty, self.char_loc = {}, set(), {}
        # What is on the disk, so only changes are written: location id -> {character id ->
        # (file path, text)}, and location id -> (file path, text). old_char_files: files from
        # before version 0.1.3 that save_registry replaces.
        self.chars_written, self.locs_written, self.old_char_files = {}, {}, []
        # (gamemode key, list id) -> (file path, text) of its run (saves.py)
        self.saves_written = {}
        self.sound_written = None           # the text of sound.json as last written (state.py)
        self.chars_save_failed = False      # True after a failed save was reported in the log
        self.taken_ids = None               # every character id in use (new_char_id)
        self.pending_dupes, self.missing_chars, self.twin_tags = [], {}, {}
        self.twin_numbers = {}
        self.loc_tags = {}                  # location id -> the name used in its tags
        self.old_data_moved = None          # where old files went at start-up (config.py)
        self.scan_news = {"new": [], "missing": []}    # for the start-up warning (characters.py)
        self.run_new = set()                # characters new in a known location this run
        # settings (characters.py): location tags for same names / for all characters, and
        # excluding characters without an image automatically; plus their Settings buttons
        self.tags_doublets, self.tags_always, self.auto_exclude_missing = True, False, False
        self.tags_numbers = True            # "#03" in a tag when needed (characters.py)
        # Location ids switched off in Settings (locations.py, toggle_location): their
        # characters are not in play, their progress stays.
        self.disabled_locs = set()
        self.tags_doublets_toggle = self.tags_always_toggle = self.auto_exclude_toggle = None
        self.tags_numbers_toggle = None
        self.missing_info = None            # the "N without an image" line in Settings
        # The Unmatched Characters window (characters.py)
        self.unmatched_win = self.unmatched_inner = None
        self.unmatched_refs = []
        self.locations_box = None
        self.saved_window = None            # last window size/position from the previous run
        self.start_preset = DEFAULT_WINDOW_SIZE
        self.normal_geometry = None         # last non-maximized geometry
        self.size_job = None
        self.size_buttons = {}
        set_custom_types([])                # your own resource types come with the settings (load_state)
        # Every known id in sort order, for each resource type (resources.py). all_files (state.py) is
        # the part the open gamemode can show.
        self.resources = {kind: [] for kind in TYPE_KEYS}
        self.char_type = {}                 # id -> its resource type
        self.loc_info, self.locs_unread = {}, set()    # location id -> what its resource file says /
        self.game = ""                      # the game that was chosen (a key of game_names), "" = All Games
        self.game_names, self.game_locs = {}, {}    # key -> name / its location ids (games.py)
        self.unread_told = set()            # ... locations without one / those the user was told about
        self.resource_tags = False          # setting: the resource type on every card
        self.owner_tags = True              # setting: the character a resource belongs to on its card
        self.owners = {}                    # resource id -> {character name: ids} (assign.py)
        self.resource_tags_toggle = self.owner_tags_toggle = None    # their On/Off buttons in Settings
        self.types_box = self.type_button = None   # the rows of the Custom Resource Types card, Add Type
        self.slot_rows = {}                 # (gamemode key, slot) -> frame of its type buttons (Settings)
        self.lists = all_lists()            # id -> list data
        self.list_order = list(self.lists)
        # list id -> (file path, text) last written by save_lists (state.py)
        self.lists_written = {}
        self.active_list = MAIN_LIST
        self.archive_win = None
        self.archive_canvas = None
        self.archive_inner = None
        self.archive_refs = []
        self.restore_all_button = None
        self.sound = SoundFx()
        # The gamemodes (gamemodes.py): one object per gamemode by its key, and the open one.
        # Their settings, buttons and rules are in these objects.
        self.modes = {cls.key: cls(self) for cls in GAMEMODES}
        self.mode = self.modes[GAMEMODES[0].key]
        self.game_button = None             # the drop-down with the games, above that one
        self.mode_button = None             # the gamemode drop-down above the portrait
        # Their On/Off buttons and numbers in Settings: (gamemode key, attribute) -> widget
        self.mode_widgets = {}
        self.headline = DEFAULT_HEADLINE    # setting: the title above the main portrait
        self.headline_label = self.headline_var = None
        self.used_backup = False            # the settings file was damaged and the backup was used
        self.save_failed = False            # a failed save was already reported
        self.headline_save_job = None       # a headline change waiting to be saved (settings.py)
        self.highlight_refs, self.hover_ref = (), None   # grid outlines (kept alive, grid.py)
        self.release_job = None             # closes the zip files when the app is idle
        self.settings_tab = "characters"    # the Settings page shown when it opens
        self.settings_pages, self.tab_buttons = None, {}
        self.settings_holder = self.settings_sb = self.settings_sb_room = None
        self.cache_tidied = False
        self.backup_notice_shown = False
        self.error_shown = False            # a problem notice was already shown this run
        self.log_label, self.log_buttons = None, None
        self.rescan_label, self.rescan_job = None, None
        self.sound_toggle = self.sound_test = None
        self.volume_label = None
        self.volume_slider = None
        self.settings_canvas = None
        self.icon_choice = DEFAULT_ICON     # a preset key or "custom"
        self.icon_refs = []
        self.icon_tile_refs = []
        self.icon_row = None
        self.icon_name_label = None
        self.shortcut_button = self.shortcut_label = None    # Create Desktop Shortcut and its text
        self.list_button = None
        # True while a Windows file chooser is open (set in locations.py, settings.py and
        # state.py); on_main_focus in dialogs.py then leaves the focus alone.
        self.native_dialog_open = False
        self.lists_box = None
        self.list_sort = "own"              # setting: how the lists are sorted (LIST_SORTS, config.py)
        self.list_sort_button = None        # its drop-down button in Settings
        self.list_rows = None               # moves the rows of the Lists card (RowDrag, dragging.py)
        self.lists_card = None
        self.list_buttons = {}
        self.settings_list_sel = MAIN_LIST
        self.small_tiles = {}
        # The canvases of open windows that scroll with the wheel (register_scroll in grid.py).
        self.scroll_areas = []
        self.archive_note = None
        self.shown = None        # what is displayed right now (differs while rolling)
        self.rolling = False
        self.characters = []
        self.thumbs = {}         # name -> (normal, dimmed) PhotoImage
        self.tiles = {}          # (name, fast) -> PhotoImage for the big portrait (see get_tile)
        self.tile_size = None
        self.theme = (BORDER, BORDER)
        self.grid_refs = []
        self.grid_cols = 1
        self.grid_x0 = px(6)
        self.grid_height = 1
        self.last_grid_width = 0
        self.redraw_job = None
        self.glow_item = self.frame_item = self.hover_item = None
        self.hover_name = None
        self.settings_win = None
        self.closing = False                # True once the main window is being destroyed

        self.frame_pref = True              # setting: custom window frame (applies on restart)
        self.frameless = True               # what this run actually uses
        self.maximized = False              # (frameless mode keeps its own maximized state)
        # Edge resizing of the borderless window (see window.py): the drag in progress, the
        # mouse cursor shown now, and the cursor names this Tk version knows.
        self.resize_state = None
        self.cursor_now = None
        self.resize_cursors = {}
        self.title_bars = []
        self.frame_buttons = {}
        self.frame_note = None
        self.frame_restart = None           # "Restart Now" button of the Window Frame card
        # setting: the app font (see theme.py). The saved choice is copied into theme.py by
        # apply_state at start-up only; a change in Settings applies after a restart.
        self.font_family = theme.DEFAULT_FONT_FAMILY
        self.font_bold = theme.DEFAULT_FONT_BOLD
        self.font_buttons, self.font_bold_toggle = {}, None
        self.font_note = self.font_restart = self.font_preview = None
        # The single-instance lock (instance.py). main() in fog_roulette.py sets it; it stays
        # None in the tests, which start many windows one after the other.
        self.instance = None
        # The Undo bar after Won!, Exclude and Lost! (game.py): the widget, what Undo would do,
        # and the timer that hides it again.
        self.undo_bar, self.undo_action, self.undo_job = None, None, None
        # The animations of the portrait (keys of animations.py), chosen in Settings
        self.select_animation = CHOICES["select"][1]
        self.complete_animation = CHOICES["complete"][1]
        self.lost_animation = CHOICES["lost"][1]
        self.checkpoint_animation = CHOICES["checkpoint"][1]
        self.progress_animation = CHOICES["progress"][1]        # the ticks on the cards
        # settings (Gameplay > Undo): the bar on/off and how many seconds it stays
        self.undo_enabled, self.undo_seconds = True, 6
        self.undo_toggle = self.undo_label = self.undo_slider = None    # their Settings widgets
        self.sound_group_widgets = {}       # the Sound tab's group cards (settings.py)
        # The search box above the grid (built in build_search, used in grid.py):
        # grid_names = the cards shown now (the characters in play that match the search).
        self.search_var = self.search_entry = self.search_hint = self.search_clear = None
        self.search_job = None
        self.search_last = ""               # the search text the grid shows now (lower case)
        self.grid_names = []
        # The grid's order (sort_names in grid.py): a value of SORT_MODES (config.py), and
        # whether it is turned around.
        self.sort_by, self.sort_reverse = "number", False
        self.file_numbers = False           # setting: the file's number on the cards too (lower right)
        self.numbers_toggle = None          # its On/Off button in Settings
        self.skip_zeroes = False            # setting: that number without zeroes in front (1, not 01)
        self.zeroes_toggle = self.zeroes_label = None    # its button and headline in Settings
        self.grid_tag_row = False           # True while a grid card shows a location tag
        # The history (history.py): games = every Won!/Lost! (and roll), runs = finished runs
        # (won, lost, reset; roulette.py), both oldest first. Saved per gamemode and list.
        self.games, self.runs = [], []
        self.history_enabled = True         # setting: record the history at all
        self.roll_history = False           # setting: also record every roll result
        self.history_toggle = self.roll_history_toggle = None    # their Settings buttons
        # The Statistics window and what it shows (filter: a list id or None = all lists).
        self.history_win = None
        self.history_filter, self.history_view, self.history_sort = None, "games", "games"
        self.history_tile_cache = {}         # small pictures of the Statistics window
        self.history_button = None          # the Statistics button next to Excluded

        # ---- Settings from the last run. Everything below depends on them (frame mode,
        # window size and position, icon...), so load_look must stay first.
        self.state_data = None              # state.json between load_look and load_state (state.py)
        self.load_look()
        # Fonts used to measure text (list button, grid names). Made after load_look, because
        # the saved font choice is only known from here on.
        self.f_list = tkfont.Font(font=font(13, True))
        self.f_card = tkfont.Font(font=font(11))
        self.f_tag = MeasuredFont(font=font(9, True))     # the location tag on grid cards
        # The frame mode is read only here, at start-up: it cannot change while the window
        # exists, which is why the setting says "applies on restart".
        self.frameless = self.frame_pref
        if self.frameless:
            self.overrideredirect(True)     # no Windows border; the app draws its own title bar
        self.apply_icon()
        # Size and position (needs the settings and the frame mode, so after both).
        self.apply_initial_window()
        # The loading window is centred where the main window will appear, so it needs the
        # window placement from the line above.
        if self.use_splash:
            self.splash = Splash(self, self.loading_center())
        # Stage numbers move the loading bar (see loading_state). Each set_stage also redraws
        # the loading window once, because the main loop is not running yet.
        self.set_stage(1)
        self.load_state()                   # lists, progress, statistics ... step by step
        # Starts preparing the sounds in a background thread (sound.ready is set when done).
        self.sound.warmup()
        self.set_stage(2)
        self.build_ui()
        self.set_stage(3)
        self.enable_dark_titlebar()
        # Finds the images in all resource locations and starts the picture workers.
        self.scan_folder()
        # Stage 4: from now on the loading bar follows the grid pictures (thumb_done).
        self.set_stage(4)
        self.refresh_all()
        self.after_idle(self.draw_grid)
        self.mode.opened()
        # Space and Enter do what the open gamemode says (Roulette: Roll and Won!), except while
        # typing in a text box (the search).
        self.bind("<space>", lambda e: None if isinstance(e.widget, tk.Entry) else self.mode.on_space())
        self.bind("<Return>", lambda e: None if isinstance(e.widget, tk.Entry) else self.mode.on_enter())
        # Ctrl+F jumps into the search box.
        self.bind("<Control-f>", lambda e: self.search_entry.focus_set())
        self.bind("<Control-F>", lambda e: self.search_entry.focus_set())
        # Ctrl+Z undoes the step the Undo bar offers (both letter cases: with Caps Lock on).
        # Not in a text box: there it belongs to the text.
        for key in ("<Control-z>", "<Control-Z>"):
            self.bind(key, lambda e: None if isinstance(e.widget, tk.Entry) else self.undo_last(e))
        # The window's own close button (and Alt+F4) calls on_close, which saves first.
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.bind("<Configure>", self.on_root_configure)
        self.bind("<FocusIn>", self.on_main_focus)
        if self.frameless:
            # Without a Windows border there are no resize edges, so the app makes its own
            # (see window.py). Each entry tries the Windows cursor name first and falls back
            # to the X11 name that other systems know.
            self.resize_cursors = {
                "we": self.pick_cursor(("size_we", "sb_h_double_arrow")),
                "ns": self.pick_cursor(("size_ns", "sb_v_double_arrow")),
                "nwse": self.pick_cursor(("size_nw_se", "bottom_right_corner")),
                "nesw": self.pick_cursor(("size_ne_sw", "bottom_left_corner"))}
            # bind_all = for every widget of the app, so the edges work even when the mouse
            # is over a button near the edge. add="+" keeps other bind_all handlers.
            self.bind_all("<Motion>", self.on_global_motion, add="+")
            self.bind_all("<ButtonPress-1>", self.on_global_press, add="+")
            self.bind_all("<B1-Motion>", self.on_global_drag, add="+")
            self.bind_all("<ButtonRelease-1>", self.on_global_release, add="+")
            self.update_caption()
            # With the loading window, finish_loading calls apply_frame_style. Without it,
            # it runs 80 ms later, once the window really exists on screen.
            if not self.use_splash:
                self.after(80, self.apply_frame_style)
        if not self.use_splash:
            self.revealed = True

    def build_search(self, head):
        """Builds the search box at the right of the header above the grid.

        A rounded-looking box (a frame with a 1 px border that turns violet while typing)
        holding a drawn magnifier, the text box itself, a grey "Search" placeholder and an
        x button that empties it. Typing filters the grid (on_search_change in grid.py);
        Esc empties it; Ctrl+F (bound in __init__) jumps into it.
        The box belongs to the header's parent and is only shown inside the header
        (pack in_=head), so fit_header (grid.py) can move it into the tip row below when the
        window is too narrow for buttons and search box side by side.
        """
        box = tk.Frame(head.master, bg=CARD, highlightthickness=1, highlightbackground=BORDER,
                       highlightcolor=ACCENT)
        self.search_box = box
        box.pack(in_=head, side="right", padx=(px(12), 0), ipady=px(3))
        # The magnifier: a circle and a short handle, drawn on a tiny canvas.
        icon = tk.Canvas(box, width=px(18), height=px(18), bg=CARD, highlightthickness=0)
        icon.create_oval(px(2), px(2), px(12), px(12), outline=MUTED, width=max(1, px(2)))
        icon.create_line(px(11), px(11), px(16), px(16), fill=MUTED, width=max(1, px(2)),
                         capstyle="round")
        icon.pack(side="left", padx=(px(8), px(4)))
        self.search_var = tk.StringVar(self)
        self.search_entry = tk.Entry(box, textvariable=self.search_var, bg=CARD, fg=TEXT,
                                     insertbackground=TEXT, relief="flat", bd=0,
                                     highlightthickness=0, font=font(12), width=14)
        self.search_entry.pack(side="left", fill="y", padx=(0, px(4)))
        # The x button; on_search_change shows it only while there is text.
        self.search_clear = tk.Label(box, text="\u00d7", bg=CARD, fg=MUTED, font=font(14),
                                     cursor="hand2")
        self.search_clear.bind("<Button-1>", self.clear_search)
        # The placeholder lies over the empty text box; a click on it starts typing.
        self.search_hint = tk.Label(box, text="Search", bg=CARD, fg=DIM, font=font(12))
        self.search_hint.bind("<Button-1>", lambda e: self.search_entry.focus_set())
        self.search_hint.place(x=px(30), rely=0.5, anchor="w")
        self.search_var.trace_add("write", self.on_search_change)
        self.search_entry.bind("<Escape>", self.clear_search)
        self.search_entry.bind("<FocusIn>", lambda e: self.on_search_change())
        self.search_entry.bind("<FocusOut>", lambda e: self.on_search_change())

    def build_ui(self):
        """Creates all widgets of the main window. Called once from __init__.

        Layout: (custom title bar or a thin colour stripe), a header with the drop-down of the games,
        the headline and the Settings button, then the main area: the left column (the gamemode drop-down, the
        portrait and the panel of the open gamemode) and the right side (list menu, Excluded button, hint and the character grid).
        The buttons under the portrait belong to the gamemode (gamemodes.py, roulette.py); the
        grid events go to grid.py.
        """
        if not self.frameless:        # (the borderless window has the same thin border on every side)
            # With the normal Windows frame: a 4 px colour gradient across the top.
            stripe = tk.Canvas(self, height=px(4), bg=BG, highlightthickness=0)
            stripe.pack(fill="x")

            def draw_stripe(e):
                """Redraws the gradient at the new width whenever the stripe is resized."""
                stripe.delete("all")
                # Stored on self so the PhotoImage is not thrown away (it would turn blank).
                self._stripe = ImageTk.PhotoImage(gradient_strip(max(e.width, 2), px(4), ACCENT, ACCENT2))
                stripe.create_image(0, 0, image=self._stripe, anchor="nw")
            stripe.bind("<Configure>", draw_stripe)
        if self.frameless:
            # The app's own title bar (widgets.py) with minimize, maximize and close buttons.
            TitleBar(self, self, self, "Fog Roulette", ("min", "max", "close"),
                     self.on_close).pack(fill="x")

        header = tk.Frame(self, bg=BG)
        header.pack(fill="x", padx=px(24), pady=(px(10) if self.frameless else px(16), px(12)))
        # Which game is shown (games.py): as wide as the left column below, or a little narrower when
        # the headline needs the room (apply_headline in settings.py).
        self.game_button = RoundButton(header, "All Games  \u25be", self.open_game_menu, "neutral",
                                       width=px(400), height=px(42), size=13)
        self.game_button.pack(side="left", pady=px(2))
        # The headline is in the middle of the window, whatever is on its sides.
        self.headline_label = tk.Label(header, text=self.headline, bg=BG, fg=HEAD_COLOR,
                                       font=font(24, True))
        self.headline_label.place(relx=0.5, rely=0.5, anchor="center")
        self.header = header
        self.apply_headline()
        header.bind("<Configure>", lambda e: self.apply_headline())
        # "\u2699" is the gear symbol.
        self.settings_button = RoundButton(header, "\u2699  Settings", self.open_settings,
                                           kind="neutral", width=px(132), height=px(40), size=12)
        self.settings_button.pack(side="right")

        main = tk.Frame(self, bg=BG)
        main.pack(fill="both", expand=True, padx=px(24), pady=(0, px(24)))

        # Left column, top to bottom: the gamemode drop-down, the portrait, the panel of the
        # open gamemode (its buttons and bars). The panel is packed before the portrait, so it
        # can never be pushed out of the window by a large portrait (show_mode_panel).
        # The column is a fixed 400 px wide (scaled); the games button above has the same width.
        left = tk.Frame(main, bg=BG, width=px(400))
        left.pack(side="left", fill="y")
        left.pack_propagate(False)
        # As high as the list button on the right, so the two drop-downs are in one row.
        self.mode_button = RoundButton(left, "", self.open_mode_menu, "neutral", height=px(42), size=13)
        self.mode_button.pack(side="top", fill="x", pady=(0, px(10)))
        for i, mode in enumerate(self.modes.values()):
            self.loading_step(0.20 + 0.01 * i, f"Preparing gamemodes\u2026  {i + 1} / {len(self.modes)}"
                                               f"  \u00b7  {mode.name}")
            mode.panel = tk.Frame(left, bg=BG)
            mode.build(mode.panel)
        self.portrait = PortraitView(left, self)
        self.portrait.pack(side="top", fill="both", expand=True)
        self.show_mode_panel()

        # Right: all characters
        right = tk.Frame(main, bg=BG)
        right.pack(side="left", fill="both", expand=True, padx=(px(22), 0))
        head = tk.Frame(right, bg=BG)
        head.pack(fill="x", pady=(0, px(6)))
        # "\u25be" is a small down-pointing triangle (the menu arrow).
        self.list_button = RoundButton(head, "All Characters  \u25be", self.open_list_menu,
                                       kind="neutral", width=px(270), height=px(42), size=13)
        self.list_button.pack(side="left")
        self.head_row = head
        self.archive_button = RoundButton(head, "Excluded (0)", self.open_archive,
                                          kind="neutral", width=px(150), height=px(42), size=12)
        self.archive_button.pack(side="left", padx=(px(10), 0))
        # The Statistics button opens the Statistics window (history.py).
        self.history_button = RoundButton(head, "Statistics", self.open_history, "neutral",
                                          width=px(150), height=px(42), size=12)
        self.history_button.pack(side="left", padx=(px(10), 0))
        self.build_search(head)
        # This text is replaced by "Loading images... n / total" while the grid pictures load
        # (GridMixin.update_loading_hint), and put back afterwards.
        # The tip (or "Loading images...") has a row of its own under the buttons, right
        # below the search box, so nothing can cover it. If the window is ever too narrow for
        # it, it is hidden instead of cut off (fit_hint in grid.py).
        tip_row = tk.Frame(right, bg=BG)
        tip_row.pack(fill="x", pady=(0, px(6)))
        self.tip_row = tip_row
        # The three-dots button in the right corner opens the sort menu (grid.py). It is packed
        # first, so the search box and the tip always end up on its left.
        self.sort_button = DotsButton(tip_row, self.open_sort_menu)
        self.sort_button.pack(side="right", padx=(px(8), 0))
        self.hint_label = tk.Label(tip_row, text=HINT_TEXT, bg=BG, fg=MUTED, font=font(11))
        self.hint_label.pack(side="right")
        # The row has one fixed height - enough for the button, the tip or the search box,
        # which fit_header may move in here - so the grid never jumps.
        tip_row.configure(height=max(self.hint_label.winfo_reqheight(), self.sort_button.winfo_reqheight(),
                                     self.search_box.winfo_reqheight() + px(2)))
        tip_row.pack_propagate(False)
        # The buttons and the search box share one row; fit_header (grid.py) narrows the
        # buttons a little, or moves the search box into the tip row, when space runs out.
        self.header_widths = [(self.list_button, px(270)), (self.archive_button, px(150)),
                              (self.history_button, px(150))]
        self.search_in_tip = False
        head.bind("<Configure>", lambda e: self.after_idle(self.fit_header), add="+")
        # after_idle: the row must have its new width first.
        tip_row.bind("<Configure>", lambda e: self.after_idle(self.fit_hint), add="+")
        wrap = tk.Frame(right, bg=BG)
        wrap.pack(fill="both", expand=True)
        # The Undo bar floats over the bottom of this frame (place, see offer_undo in game.py).
        self.undo_bar = UndoBar(wrap, self.undo_last)
        # The grid is one Canvas that draws all character pictures itself (grid.py).
        # yscrollincrement: one scroll "unit" is 20 px (scaled).
        self.grid_canvas = tk.Canvas(wrap, bg=BG, highlightthickness=0, yscrollincrement=px(20))
        sb = ttk.Scrollbar(wrap, orient="vertical", command=self.grid_canvas.yview,
                           style="Dark.Vertical.TScrollbar")
        # Two-way link: the scrollbar moves the canvas, and the canvas updates the scrollbar.
        self.grid_canvas.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y", padx=(px(6), 0))
        self.grid_canvas.pack(side="left", fill="both", expand=True)
        self.grid_canvas.bind("<Configure>", self.on_grid_configure)
        self.grid_canvas.bind("<Button-1>", self.on_grid_click)
        self.grid_canvas.bind("<Double-1>", self.on_grid_double_click)
        self.grid_canvas.bind("<Button-3>", self.on_grid_right_click)
        self.grid_canvas.bind("<Motion>", self.on_grid_motion)
        self.grid_canvas.bind("<Leave>", lambda e: self.set_hover(None))
        # The mouse wheel and the touchpad scroll what is under the mouse, in every window of
        # the app (see bind_wheel and scroll_target in grid.py).
        self.bind_wheel()
        self.wheel_scrollbar(sb)
        # The version number, small and grey in the bottom right corner (left of the
        # scrollbar). place() puts it on top of the window without moving anything.
        self.version_label = tk.Label(self, text=f"v{VERSION}", bg=BG, fg=DIM, font=font(9))
        self.version_label.place(relx=1.0, rely=1.0, anchor="se", x=-px(26), y=-px(6))

    def set_stage(self, n):
        """Records how far the start-up has come (0-4) and redraws the loading window once.

        Called from __init__. The main loop is not running yet, so the loading window would
        not move on its own; splash.step() draws one frame right now.
        """
        self.stage = n
        self.loading_detail = None
        if self.splash is not None:
            self.splash.step()

    def loading_step(self, frac, text):
        """Shows a finer step of the start-up on the loading window (e.g. "Reading
        locations... 2 / 5 . Killers"), with the bar at frac (0..1). Called by load_state and what it
        reads (characters, lists, save files, statistics), build_ui (the gamemodes) and
        scan_folder (the locations). Only while the loading window is open and
        before stage 4 (the pictures); does nothing otherwise, so scan_folder can call it on
        every scan. Redraws once, because the main loop is not running yet."""
        if self.splash is None or self.stage >= 4:
            return
        self.loading_detail = (frac, text)
        self.splash.step()

    def loading_center(self):
        """The screen point (x, y) where the loading window should be centred.

        That is the centre of where the main window will appear: the work area of its monitor
        when it starts maximized, else the planned geometry (start_geo, set by place_window in
        window.py), else the middle of the main screen.
        """
        if self.frameless and self.maximized:
            x, y, w, h = self.work_area()
            return x + w / 2, y + h / 2
        g = getattr(self, "start_geo", None)
        if g:
            # start_geo is (width, height, x, y).
            return g[2] + g[0] / 2, g[3] + g[1] / 2
        return self.winfo_screenwidth() / 2, self.winfo_screenheight() / 2

    def loading_state(self):
        """(progress 0..1, text) for the loading bar.

        Called by the loading window (Splash.step in widgets.py) on every frame. Stages 0-3
        have fixed values, refined by loading_step (see there). From stage 4 the bar goes from 40 % to 90 % while the grid
        pictures load (with the name of the last one), then counts the sounds being prepared,
        then shows 100 %.
        """
        if self.stage < 4 and self.loading_detail:
            return self.loading_detail
        # "\u2026" is the "..." character.
        early = {0: (0.04, "Starting\u2026"), 1: (0.05, "Reading settings\u2026"),
                 2: (0.20, "Building the window\u2026"), 3: (0.24, "Reading resource locations\u2026")}
        if self.stage in early:
            return early[self.stage]
        if self.thumb_done < self.thumb_total:
            # max(..., 1) avoids a division by zero.
            # "\u00b7" is a middle dot; the name is the character whose picture just arrived.
            last = f"  \u00b7  {self.thumb_last}" if self.thumb_last else ""
            return (0.40 + 0.50 * self.thumb_done / max(self.thumb_total, 1),
                    f"Loading images\u2026  {self.thumb_done} / {self.thumb_total}{last}")
        if not self.sound.ready.is_set():
            done, total = self.sound.warm_done, max(self.sound.warm_total, 1)
            return 0.90 + 0.08 * done / total, f"Preparing sounds\u2026  {done} / {total}"
        return 1.0, "Ready"

    def loading_ready(self):
        """True when the start-up is complete: all stages run, all grid pictures loaded and
        the sounds prepared. Checked by Splash.tick before it calls finish_loading."""
        return (self.stage >= 4 and self.thumb_done >= self.thumb_total
                and self.sound.ready.is_set())

    def finish_loading(self):
        """Everything is loaded: close the loading window and show the main window.

        Called once by Splash.tick (widgets.py) when loading_ready() is True and the minimum
        time has passed, or after SPLASH_TIMEOUT seconds. Side effects: shows the window,
        applies a waiting maximize, starts the fade-in and, if the settings file was damaged,
        tells the user that the safety copy was used.
        """
        if self.revealed:
            return
        splash, self.splash = self.splash, None
        try:
            self.apply_frame_style()                 # taskbar button etc. while still hidden
        except Exception:
            pass
        # Lets tkinter finish all pending layout work, so the window appears complete.
        self.update_idletasks()
        fade = bool(self.FADE)
        if fade:
            # "-alpha" is the window's opacity (0 = invisible). Start invisible, then fade_in.
            # Some systems do not support it (TclError); then the window just appears.
            try:
                self.attributes("-alpha", 0.0)
            except tk.TclError:
                fade = False
        self.deiconify()
        self.fit_mode_height()                      # (gamemodes.py)
        if self.pending_zoom is not None:
            # A maximize was asked for while the window was hidden (see zoom in window.py).
            flag, self.pending_zoom = self.pending_zoom, None
            self.zoom(flag)
        if splash is not None:
            splash.close()
        # Brings the keyboard focus to the main window a moment after it appeared (Windows
        # may otherwise leave the focus on another program).
        self.after(60, self.focus_force)
        self.after_idle(self.draw_grid)
        if fade:
            self.fade_in(0)
        else:
            self.revealed = True
        # The start-up messages come one after the other (each waits until it is closed),
        # 600 ms after the fade-in, so they never pile up on top of each other.
        self.after(600, self.startup_notices)

    def startup_notices(self):
        """The messages that may be due after start-up, shown one after another: files of
        an older version were moved aside, the settings came from the safety copy, two images with the same name
        (characters.py), locations without a resource file, and new or missing characters."""
        if self.old_data_moved:
            # Files from before the ids were moved aside (load_state); say so once.
            where, self.old_data_moved = self.old_data_moved, None
            self.ask("Fresh Start",
                     "This version keeps permanent ids for characters and locations, so the "
                     "saved settings, lists and history of the earlier version were not loaded. "
                     f"They were moved to:\n{where}\n\nAdd your resource locations again in "
                     "Settings.")
        if self.used_backup and not self.backup_notice_shown:
            self.backup_notice_shown = True
            # "\u203a" is the small arrow "›".
            self.ask("Settings Restored",
                     "The settings file was damaged, so the app used its safety copy.\n\n"
                     "Your progress is back as of the last save before the problem. Details "
                     "are in the Problem Log (Settings \u203a Data \u203a Problem Log).")
        if self.pending_dupes:
            self.ask_duplicates()                   # images with the same name (characters.py)
        self.show_unread_news()                     # locations without a resource file (resource_window.py)
        self.show_scan_news()                       # new / missing characters (characters.py)

    def fade_in(self, n):
        """Fades the main window in: step n of 6, one step every 18 ms (about 0.1 s in all).

        Started by finish_loading with n=0; each step schedules the next one with after().
        Sets self.revealed = True when fully visible.
        """
        steps = 6
        try:
            self.attributes("-alpha", min(1.0, n / steps))
        except tk.TclError:
            # Transparency not available: jump to the end.
            n = steps
        if n >= steps:
            self.revealed = True
            return
        self.after(18, self.fade_in, n + 1)

    def on_close(self):
        """Called when the user closes the window (close button, Alt+F4): saves, then closes."""
        self.save_state()
        self.destroy()

    def destroy(self):
        """However the window is closed: stop the worker threads and close the zip files first.

        This overrides tk.Tk.destroy, so it also runs when the window is closed without
        on_close (for example by the tests). Steps: stop the picture work and the threads,
        close the zip files, cancel all waiting after() timers, destroy the window, then wait
        briefly for the worker threads and run the garbage collector here on the main thread.
        """
        self.closing = True
        # Keep our own reference: shutdown_pool sets self.thumb_pool to None, but the
        # threads are still needed at the end to wait for them.
        pool = self.thumb_pool
        try:
            self.cancel_thumbs()
            self.shutdown_pool()
            self.store.close()
        except Exception:
            pass
        # Timers still waiting (animations, confetti, ...) are cancelled. Only the timer itself:
        # its callback is removed by tkinter when the widget it belongs to is destroyed.
        # ("after info" is the Tcl command that lists the ids of all waiting timers.)
        try:
            jobs = self.tk.splitlist(self.tk.call("after", "info"))
        except tk.TclError:
            jobs = ()
        for job in jobs:
            try:
                self.tk.call("after", "cancel", job)
            except tk.TclError:
                pass
        super().destroy()
        # Window objects must only ever be cleaned up on this (the main) thread; Tk aborts the
        # program otherwise. Python's garbage collector can run on any thread, so: let the
        # worker threads finish their current picture (briefly), then clean up here, now.
        # At most 3 seconds in total for all threads together (one shared deadline).
        # _threads is an internal attribute of ThreadPoolExecutor, hence getattr with a default.
        if pool is not None:
            deadline = time.time() + 3
            for worker in list(getattr(pool, "_threads", ())):
                worker.join(max(0.0, deadline - time.time()))
        gc.collect()
