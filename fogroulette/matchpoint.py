r"""Fog Roulette - The gamemode "Matchpoint Roulette": several wins complete a character.

WHAT THIS FILE IS FOR
It is played like Roulette (roulette.py), but one win is not enough: a character is completed
when it has a certain number of wins (Wins Needed, a setting). Every character collects its own
wins, and they stay when another one is rolled. The small bar in the main portrait shows the
wins of the selected character; the big completion bar moves up when a character is completed.

This file holds one class, Matchpoint. It inherits from Roulette, so everything that is not
written here works as described there. The object is app.modes["matchpoint"].

ITS OPTIONS (Settings > Gameplay)
- Wins Needed: 1 to 99, for all lists.
- Losses Cost Wins (also the "-1" on the portrait): Lost! takes one win away from the character. Only at 0 wins it costs a
  life, if Lives are on. While the option is off, Lost! works as in Roulette.
- Completion Required (also the padlock on the portrait): no reroll and no other character
  until the selected one has all its wins. Before the first match of a run you can still
  click another card, if cards can be clicked (Free Picking, or Free Picking While Rolling).
- Lives: as in Roulette.
- Completion Progress (also the trophy): only switches the big bar on or off. Wins still count
  and completed characters are still not rolled, or the gamemode would lose its point.

HOW IT WORKS
- The wins are in the progress of the list, progress()["wins"] = {character id: number}
  (config.new_progress), and in the save file of the run (saves.py). "completed" is a set as in
  Roulette: count_win adds the character when it reaches Wins Needed.
- A completed character stays completed when Wins Needed is raised. When it is lowered,
  characters that already have enough wins are completed - but only once Settings is closed
  (opened()), so clicking past a number by mistake completes nobody. Other lists follow when
  they are opened.
- A completed character is finished: Lost! is grey for it. "Undo Won" takes back its last win.
"""
from .roulette import Roulette


class Matchpoint(Roulette):
    """The gamemode Matchpoint Roulette: Roulette with several wins per character."""
    key, name = "matchpoint", "Matchpoint Roulette"
    RESET_TEXT = "set the wins of all characters of this list back to zero"
    done_is_final = True

    def __init__(self, app):
        """Sets the default settings; load_settings replaces them with the saved ones."""
        super().__init__(app)
        self.wins_needed = 3                # setting: wins that complete a character
        self.losses_cost_wins = False       # setting: a loss takes a win before a life

    # ---------- Settings ----------
    @property
    def tracks(self):
        """Wins always count here; Completion Progress only concerns the big bar."""
        return True

    def load_settings(self, data):
        """Takes over the saved settings (state.json: "gamemodes" > "matchpoint")."""
        super().load_settings(data)
        self.losses_cost_wins = bool(data.get("losses_cost_wins", False))
        self.completion_required = bool(data.get("completion_required", False))
        try:
            self.wins_needed = max(1, min(99, int(data.get("wins_needed", 3))))
        except (TypeError, ValueError, OverflowError):
            pass

    def settings_data(self):
        """The settings as plain data for state.json."""
        return dict(super().settings_data(), wins_needed=self.wins_needed,
                    losses_cost_wins=self.losses_cost_wins,
                    completion_required=self.completion_required)

    def setting_cards(self):
        """The cards in Settings > Gameplay."""
        return self.picking_cards() + [
            {"title": "Wins Needed", "number": ("Wins per Character", "wins_needed", self.change_wins_needed),
             "text": "How many wins complete a character, on every list. Completed characters stay "
                     "completed when you change it. If you lower it, characters that already have "
                     "enough wins are completed when you close Settings."},
            {"title": "Losses Cost Wins", "switch": ("losses_cost_wins", self.set_losses_cost_wins),
             "text": "Lost! takes one win away from the character. At 0 wins, it costs a life "
                     "instead, if Lives are on. (Shortcut: the \u22121 on the portrait.)"},
            {"title": "Completion Required", "switch": ("completion_required", self.set_completion_required),
             "text": "You can only reroll or select another character when the current one has all "
                     "its wins. Before the first match you can still click another card, if "
                     "cards can be clicked (Free Picking). "
                     "(Shortcut: the padlock on the portrait.)"},
            self.lives_card("Lost! takes one life (with Losses Cost Wins only at 0 wins)."),
            {"title": "Completion Progress", "switch": ("completion_enabled", self.set_completion_enabled),
             "text": "The progress bar under the buttons. While it is off only this bar is greyed "
                     "out: wins still count, and completed characters are not rolled again. "
                     "(Shortcut: the trophy on the portrait.)"}]

    def change_wins_needed(self, delta):
        """Changes Wins Needed by delta (the + and - buttons in Settings); 1 to 99."""
        value = max(1, min(99, self.wins_needed + delta))
        if value != self.wins_needed:
            self.wins_needed = value
            self.app.save_state()
            self.app.refresh_all()
            self.app.update_mode_cards()

    def set_losses_cost_wins(self, on):
        """Switches Losses Cost Wins on or off (Settings or the "-1" shortcut)."""
        self.losses_cost_wins = bool(on)
        self.app.save_state()
        self.app.update_mode_cards()
        self.app.portrait.redraw()

    # ---------- What the app asks ----------
    def shortcuts(self):
        """The trophy and the heart as in Roulette; above them the padlock and the "-1"."""
        return super().shortcuts() + [("required", self.completion_required), ("cost", self.losses_cost_wins)]

    def toggle_shortcut(self, kind):
        """A click on the padlock or the "-1", or on the heart or trophy (roulette.py)."""
        if kind not in ("required", "cost"):
            super().toggle_shortcut(kind)
        elif self.app.rolling:
            return
        elif kind == "cost":
            self.set_losses_cost_wins(not self.losses_cost_wins)
            self.app.sound.play("cost_on" if self.losses_cost_wins else "cost_off")
        else:
            self.set_completion_required(not self.completion_required)
            self.app.sound.play("lock_on" if self.completion_required else "lock_off")

    def wins_bar(self, name):
        """The small bar in the main portrait: (wins, wins needed)."""
        return self.shown_wins(name), self.wins_needed

    # ---------- Counting ----------
    def loss_takes_win(self, name):
        """With Losses Cost Wins, a loss takes a win as long as the character has one."""
        return self.losses_cost_wins and self.progress()["wins"].get(name, 0) > 0

    def reset_run(self):
        """As in Roulette. With Completion Required the selected character is let go too, or the
        new run could only begin with that one."""
        if self.completion_required:
            self.app.current = self.app.shown = None
        super().reset_run()
