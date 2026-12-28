---
icon: lucide/radar
---

<!-- For the diagram. Our own copy, so that the theme does not load it from another site. -->
<script src="/assets/diagrams.js"></script>

# How scans work

A scan has up to three steps. You can use the results of each while the next one runs.

<div class="grid cards steps" markdown>

-   :lucide-folder-search: **[1. Find files](#1-find-files)**

    ---

    What is new or changed? Quick, even for a large library

-   :lucide-audio-lines: **[2. Read the tracks](#2-read-the-tracks)**

    ---

    Which audio and subtitles does each file have?

-   :lucide-list-ordered: **[3. Count subtitle lines](#3-count-subtitle-lines)**

    ---

    Only for files that don't say how many they have

</div>

This is how Babelcue decides what a file needs:

<div class="diagram" markdown>

```mermaid
%%{init: {"flowchart": {"rankSpacing": 28, "nodeSpacing": 28, "padding": 10}}}%%
flowchart TD
  file([A video]) --> changed[New or changed?]
  changed -- No --> keep([Keep the<br>last result])
  changed -- Yes --> tracks[Read the tracks]
  tracks --> need[Must lines<br>be counted?]
  need -- No --> done([Result ready])
  need -- Yes --> index[Complete index<br>in the file?]
  index -- Yes --> quick[Count from<br>the index]
  index -- No --> whole[Read the<br>whole file]
  quick --> done
  whole --> done
  linkStyle default stroke-width:2px
```

</div>

## 1. Find files

Babelcue goes through your folders and compares the size and date of every file with the last scan. Only new
and changed files go on to the next step.

!!! success "An unmounted disk does no harm"

    If a library is empty or can't be read, nothing in it is marked as gone.

Trailers named like `Movie (2010)-trailer.mkv` are skipped, and [you can skip more](settings.md#your-library).
Links to other folders (symbolic links) are not followed.

### See what changed

**History** lists what each scan found, newest first. On a phone, open it from the scan box on the overview.

- **What happened:** the file is new, changed, replaced, gone or back again. For a changed file, it also says
  whether the video or a subtitle file next to it is different.
- **Status:** before and after the change. **Needs attention** shows only the files that need something now.

If a movie or episode gets a file with another name, as with many upgrades, it is listed once as replaced.
Changed episodes of one series share a line that you can open. The first scan of a library is one line
with the number of files. Changes are kept for 90 days.

## 2. Read the tracks

For each new or changed file, Babelcue reads which audio and subtitle tracks it has. It also looks at
subtitle files next to the video. This is a quick look at a small part of the file.

## 3. Count subtitle lines

A track with far fewer lines than the others in its language is probably forced. Most files say how many
lines each track has. If one doesn't, and it has several tracks in one language, Babelcue counts:

<div class="grid cards" markdown>

-   :lucide-zap: **From the index inside the file**

    ---

    If it is an MKV. This usually takes about a second.

-   :lucide-hourglass: **By reading the whole file**

    ---

    If there is no index or it leaves lines out. This can take minutes per file.

</div>

Whole files are read one at a time, and after everything else.

??? tip "Skip this step"

    Set `COUNT_PACKETS_ENABLED=false`. Such files then keep the status they have without it.

## The queue

**See the queue**, on the overview, shows which files are left, what each still needs, and how much there is
to read. For a file that is read completely, it also shows the progress and the speed.

## Giving way to other programs

While Babelcue reads whole files, it checks how often other programs wait for the disks. The more they do,
the longer it rests between short bursts of reading. It speeds up again by itself.

| Other programs wait | Rest after each second of reading |
| --- | --- |
| Never | 0.2 seconds |
| Half of the time | about 1.2 seconds |
| Nearly always | 19 to 30 seconds |

??? tip "Read at full speed all the time"

    Set `GIVE_WAY=false`. Other programs, such as a media server, may then stutter.

## Pause and rescan

:lucide-pause: **Pause**

:   Stops all reading until you press **Continue**, even after a restart. A file that was being read
    completely starts over.

:lucide-refresh-cw: **Rescan**

:   Looks for changes now. Babelcue also does this by itself every 6 hours; the overview shows when.
    The time counts from the end of the last scan, once every file it found is read.
    `SCAN_INTERVAL_MINUTES` [changes that](settings.md#scans).
