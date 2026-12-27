# Find the videos that are missing forced subtitles

A forced subtitle translates only the parts of a movie or show that are not in your language: the Elvish,
the Dothraki, the sign on a door. Without it, you miss what they said. Players can only show it by
themselves if the file has such a track and it is marked as forced.

Babelcue scans your video library, checks every file for this, and lists what needs attention. You run it
on your own server.

[Install Babelcue](install.md){ .md-button .md-button--primary }

## What to expect

- **It never changes your videos.** Your media folder is mounted read-only.
- **It works for large libraries.** Rescans only read files that are new or changed.
- **It says why.** Each file shows its tracks and the reasons for its status.
- **You decide.** Dismiss what you don't care about, or correct a status. Rescans never undo that.

## What it does not do yet

Babelcue finds the problems, but does not fix them yet. Extracting and writing subtitle files, checking the
audio for foreign speech, and connecting to Sonarr, Radarr and Bazarr are planned. The
[README](https://github.com/joe-eklund/babelcue#features) lists what is done and what is planned.
