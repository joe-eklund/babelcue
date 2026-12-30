---
icon: lucide/globe
---

# Babelcue Index

Babelcue Index is a list of the movies and TV episodes that need forced subtitles. It is a website of its own,
with an API.

- **The community's index** will be at index.babelcue.com, free for everyone.
- **Your own:** anyone can [run one](run-your-own-index.md) and decide what is in it.

Babelcue, the app, scans the files you have and recommends what to do about them. You can use it with or without
an index, and an index with or without Babelcue.

!!! info "Not everything is ready yet"

    index.babelcue.com is not online yet, and Babelcue can't use an index yet. The parts about that describe
    the plan, and details may change.

## How they differ

|  | :lucide-server: Babelcue | :lucide-globe: Babelcue Index |
| --- | --- | --- |
| **What it is** | An app that you run on your own server | A website: the community's, or your own |
| **What it answers** | Do my files have the subtitles I need? | Does this movie or show need forced subtitles at all? |
| **How it knows** | It reads the tracks in your files | People report what they saw, and admins verify it |
| **What you need** | Docker or Podman | A browser, or a server for your own |

!!! note "No subtitles to download"

    Neither of them hosts or shares subtitle files. Babelcue looks at the files you have, and an index only
    has facts about movies and shows, such as which language is spoken and when.

## How they will work together

Babelcue can see that a file has no forced subtitle, but not whether anyone speaks another language in it.
An index can tell. With both, the titles that really need something come first.

<div class="flow" markdown>
<div markdown>
**:lucide-server: Babelcue**

On your server. Compares the list with your files.
</div>
<div class="between" markdown>
:lucide-download: **Only if you turn it on**

Babelcue downloads the whole list once a day. It sends nothing about your library.
</div>
<div markdown>
**:lucide-globe: Babelcue Index**

The community's or your own. Has one list of all titles.
</div>
</div>

You choose which index Babelcue uses: the community's, unless you enter the address of another one.

1. **Once a day, Babelcue asks if the list has changed.** If so, it downloads the new one, which is a small
   file. You can also refresh it yourself.
2. **It finds your titles in the list on your own server.** It uses their IMDb or TMDB numbers if it knows
   them, and otherwise the name and year.
3. **You see what the index says as a hint next to your files.** A hint never changes a file's status or the
   file itself.

If the index can't be reached, Babelcue keeps using the last list it downloaded.

## Your privacy

<div class="grid cards" markdown>

-   :lucide-toggle-left: **Everything is off by default**

    ---

    Babelcue does not contact any index unless you turn it on.

-   :lucide-split: **Getting the list and sending reports are separate**

    ---

    You can use the list without ever sharing anything. Sending reports is planned for later, with its own
    setting.

-   :lucide-eye-off: **The index doesn't learn what you have**

    ---

    Everyone downloads the same list, and Babelcue compares it on your server. Like any website, the index
    sees the IP address that the download comes from.

-   :lucide-lock: **Your videos and file names stay with you**

    ---

    They never leave your server.

</div>

This page will explain how to turn it on and off once Babelcue can do it.
