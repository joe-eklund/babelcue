---
icon: lucide/house
---

# Find the videos that are missing forced subtitles

Babelcue scans your video library, checks every file for forced subtitles, and lists what needs attention.
You run it on your own server.

[Install Babelcue](install.md){ .md-button .md-button--primary }
[How scans work](scans.md){ .md-button }

!!! info "What is a forced subtitle?"

    It translates only the parts of a movie or show that are not in your language: the Elvish, the Dothraki,
    the sign on a door. Without it, you miss what they said. Players can only show it by themselves if the
    file has such a track and it is marked as forced.

## What to expect

<div class="grid cards" markdown>

-   :lucide-shield-check: **It never changes your videos**

    ---

    Your media folder is mounted read-only.

-   :lucide-library-big: **It works for large libraries**

    ---

    Rescans only read files that are new or changed.

-   :lucide-message-circle-question-mark: **It says why**

    ---

    Each file shows its tracks and the reasons for its status.

-   :lucide-sliders-horizontal: **You decide**

    ---

    Dismiss what you don't care about, or correct a status. Rescans never undo that.

</div>

## With or without an index

[Babelcue Index](babelcue-and-index.md) is a separate list of the movies and TV episodes that need forced
subtitles. The community shares one, and you can [run your own](run-your-own-index.md). Babelcue does its work with or
without an index.

## What it does not do yet

Babelcue finds the problems, but does not fix them yet. These are planned:

- [ ] Extracting and writing subtitle files
- [ ] Checking the audio for foreign speech
- [ ] Connecting to Sonarr, Radarr and Bazarr
- [ ] Showing hints from an index

The [README](https://github.com/joe-eklund/babelcue#features) lists what is done and what is planned.
