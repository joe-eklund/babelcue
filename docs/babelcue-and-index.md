---
icon: lucide/link
---

# Babelcue and the Index

Babelcue checks your files. Babelcue Index will know the titles. Each works without the other.

!!! info "The Index is not online yet"

    Babelcue works without it today. This page describes the plan, and details may change.

## How they differ

|  | :lucide-server: Babelcue | :lucide-globe: Babelcue Index |
| --- | --- | --- |
| **What it is** | An app that you run on your own server | A free website |
| **What it answers** | Do my files have the subtitles I need? | Does this movie or show need forced subtitles at all? |
| **How it knows** | It reads the tracks in your files | People report what they saw |
| **What you need** | Docker or Podman | A browser |

!!! note "No subtitles to download"

    Neither of them hosts or shares subtitle files. Babelcue looks at the files you have, and the Index only
    has facts about movies and shows, such as which language is spoken and when.

## How they will work together

Babelcue can see that a file has no forced subtitle, but not whether anyone speaks another language in it.
The Index can tell. With both, the titles that really need something come first.

<div class="flow" markdown>
<div markdown>
**:lucide-server: Babelcue**

On your server. Knows your files.
</div>
<div class="between" markdown>
:lucide-arrow-left-right: **Only if you turn it on**

Babelcue asks about titles. The Index answers which of them need forced subtitles.
</div>
<div markdown>
**:lucide-globe: Babelcue Index**

A website. Knows the titles.
</div>
</div>

## Your privacy

<div class="grid cards" markdown>

-   :lucide-toggle-left: **Everything is off by default**

    ---

    Babelcue does not contact the Index unless you turn it on.

-   :lucide-split: **Asking and sending are separate**

    ---

    You can look titles up without ever sharing anything.

-   :lucide-eye-off: **Lookups don't name your titles**

    ---

    Babelcue sends the first part of a scrambled code that many titles share, gets the answers for all of
    them, and picks out yours on your own server.

-   :lucide-lock: **Your videos and file names stay with you**

    ---

    They never leave your server.

</div>

This page will explain how to turn it on and off once the Index is online.
