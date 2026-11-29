# 2026-11-29: The Changes button switches off on the second click

## What was wrong

Reported on the hosted demo: after picking a commit, clicking **Changes** again did not unmark it.
The button is lit while the list is open *or* a change is marked (`drawer || changeRef`), but the click
only toggled the list. With a change marked, the second click closed the list and the button stayed
lit, with the change still on the map. The only way out was to reopen the list and click the same
commit again.

## Fix

The button is now an on/off switch. When lit, a click closes the list **and** unmarks the change (and
stops a running tour). When unlit, it opens the list. The list's own "close" link still only hides the
list, so you can keep a change on the map with the list out of the way.

The rule lives in one pure function, `changesButton` in `viewer/src/model.js`, so it is unit-tested
(test first: it failed before the fix). The shipped viewer and the hosted demo (`demo/site`) were
rebuilt.
