# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Switches that make this fork behave differently from upstream Gacha Setup."""

# Upstream's updater downloads releases of PaoloESAN/gacha-setup and replaces the add-on
# folder with them. In this fork that would overwrite Kyoushvi's code, so it stays off.
# The fork is updated with git instead: `git fetch upstream`, then `git merge upstream/main`.
UPSTREAM_UPDATER_ENABLED = False

UPDATER_DISABLED_NOTICE = (
    "Auto-update is off in this fork",
    "Upstream updates would overwrite it",
)


def draw_updater_disabled_notice(layout):
    """Draw the note that replaces upstream's update buttons in panels and preferences."""
    column = layout.column(align=True)
    column.label(text=UPDATER_DISABLED_NOTICE[0], icon="INFO")
    column.label(text=UPDATER_DISABLED_NOTICE[1])
