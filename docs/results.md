---
icon: lucide/list-checks
---

<!-- For the diagram. Our own copy, so that the theme does not load it from another site. -->
<script src="/assets/diagrams.js"></script>

# Results and statuses

## Which subtitle you need

This depends on the languages you understand, which you set with
[`MY_LANGUAGES`](settings.md#your-library).

| The video has | You need |
| --- | --- |
| Audio in one of your languages, even if it is not the default | A forced subtitle in that language, for the foreign parts |
| No audio in your languages | A full subtitle in one of them, marked as forced or not |

Subtitles in other languages are never reported as missing.

??? info "If you understand several languages"

    The first one in your list that the video has audio in counts, unless its default audio is already one of
    them.

### If you prefer the original audio

Say a movie is in Chinese and also has an English dub. Babelcue expects you to watch the dub, so it looks for
a forced English subtitle. If you would rather watch it in Chinese, set `PREFER_ORIGINAL_AUDIO=true`. Then
you need a full English subtitle, and a forced one is not enough.

| English subtitles in the file | Normally | With `PREFER_ORIGINAL_AUDIO=true` |
| --- | --- | --- |
| None | <span class="status missing">Missing</span> | <span class="status missing">Missing</span> |
| Only a forced one | <span class="status ok">OK</span> | <span class="status missing">Missing</span> |
| Only a full one | <span class="status derivable">Derivable</span> | <span class="status ok">OK</span> |
| Both | <span class="status ok">OK</span> | <span class="status ok">OK</span> |

!!! note "The default audio track counts as the original"

    If the dub is the default, Babelcue still goes by the dub. Videos whose default audio is in one of your
    languages are not affected.

## What the statuses mean

| Status | Meaning | What helps |
| --- | --- | --- |
| <span class="status fixable">Fixable</span> | A track looks forced, by its title or because it is much smaller than the others, but is not marked | Mark it as forced |
| <span class="status derivable">Derivable</span> | There is a full text track that a forced one could be made from | Find a forced subtitle, or make one |
| <span class="status missing">Missing</span> | There is no subtitle in your language | Find a subtitle |
| <span class="status image-only">Image only</span> | There are only image subtitles (PGS or VobSub), and none is marked as forced | Find a text subtitle |
| <span class="status unknown">Unknown</span> | The language of the audio is not labeled | Set the main language |
| <span class="status error">Error</span> | The file could not be read | Check the file |
| <span class="status ok">OK</span> | The subtitle you need exists | Nothing |
| <span class="status not-applicable">Not applicable</span> | There is nothing to translate, or you said so | Nothing |

Babelcue asks these questions in order, and the first answer that fits decides:

<div class="diagram wide" markdown>

```mermaid
%%{init: {"flowchart": {"rankSpacing": 28, "nodeSpacing": 28, "padding": 10}}}%%
flowchart TD
  read[Can the file<br>be read?] -- No --> error([Error])
  read -- Yes --> known[Is the audio<br>language labeled?]
  known -- No --> unknown([Unknown])
  known -- Yes --> mine[Is there audio in<br>your language?]
  mine -- No --> full[A full subtitle in<br>your language?]
  full -- Yes --> ok1([OK])
  full -- No --> missing1([Missing])
  mine -- Yes --> marked[A subtitle marked<br>as forced?]
  marked -- Yes --> ok2([OK])
  marked -- No --> looks[A text track that<br>looks forced?]
  looks -- Yes --> fixable([Fixable])
  looks -- No --> text[Any text<br>track?]
  text -- Yes --> derivable([Derivable])
  text -- No --> image[Any image<br>subtitles?]
  image -- Yes --> only([Image only])
  image -- No --> missing2([Missing])

  classDef ok stroke:#009966,stroke-width:3px
  classDef missing stroke:#a800b7,stroke-width:3px
  classDef fixable stroke:#00a6f4,stroke-width:3px
  classDef derivable stroke:#8e51ff,stroke-width:3px
  classDef only stroke:#fb64b6,stroke-width:3px
  classDef unknown stroke:#90a1b9,stroke-width:3px
  classDef error stroke:#e7000b,stroke-width:3px
  class ok1,ok2 ok
  class missing1,missing2 missing
  class fixable fixable
  class derivable derivable
  class only only
  class unknown unknown
  class error error
  linkStyle default stroke-width:2px
```

</div>

If you set a status yourself, that one counts instead. [Silent movies](#silent-movies-and-mixed-languages) skip
these questions. With `PREFER_ORIGINAL_AUDIO=true`, "audio in your
language" means the default audio track.

!!! note "Not every file on the list has a problem"

    Babelcue can't hear yet whether a video has foreign speech at all. A movie that is entirely in your
    language is listed as Derivable or Missing too. Mark it as not applicable, or dismiss it.

!!! tip "Why did it get this status?"

    Open a file to see its tracks and the reasons.

### Silent movies and mixed languages

Two labels on the audio have a meaning of their own. Plex shows them as the language of the track.

| Label | What Babelcue does |
| --- | --- |
| **No linguistic content** (`zxx`) | There is no speech, as in a silent movie. With a subtitle in your language it is <span class="status ok">OK</span>, without one <span class="status not-applicable">Not applicable</span> |
| **Multiple languages** (`mul`) | The title of the track decides, such as "Japanese and English". If it names your language, you need a forced subtitle for the rest. If it names only others, you need a full one. If it names none, the status is <span class="status unknown">Unknown</span> |

!!! note "Babelcue can't read text in the picture yet"

    Title cards in another language, and subtitles that are already part of the picture, are not noticed. Set
    the status of such a movie yourself: Missing for the first, Not applicable for the second.

## Decide for yourself

**Decide…**, on a title or a file, has four choices. For a title, they apply to all its files, including new
ones. Rescans never undo them, but you can.

| Choice | Use it when |
| --- | --- |
| :lucide-eye-off: **Dismiss** | You don't want to see it under Needs attention. Its status stays |
| :lucide-circle-slash: **Not applicable** | It has no foreign dialogue, so nothing is needed |
| :lucide-tag: **Set status** | Babelcue got it wrong |
| :lucide-languages: **Set main language** | The language of the audio is missing or wrong |

## Where forced subtitles can be

A copy of a movie can have them in different ways. Babelcue Index uses the same words.

| In the copy | What it means | What Babelcue does |
| --- | --- | --- |
| :lucide-captions: **Subtitle track** | You can turn it on and off | Finds it if the track is marked as forced. If it is not marked, Babelcue can still recognize a text track |
| :lucide-flame: **Burned into the picture** | Part of the video, so you always see them | Can't see them. Set the file to Not applicable |
| :lucide-file-x: **Missing** | The copy does not have them | Lists the file |

!!! note "Marked lines within a full track"

    Some discs have no forced track of their own. Instead, the lines you need are marked as forced inside the
    track with all subtitles. Babelcue can't see marks on single lines yet, so it doesn't list such a file as
    OK.

!!! note "Needed is about the movie, not about your copy"

    A movie with burned-in subtitles still needs them to be understood. Your copy just has them already, so
    there is nothing to do.

## Subtitle files next to a video

Give them the same name as the video, and a language code. Add `forced` for a forced one:

``` { .text title="Next to each other" }
Movie (2010).mkv
Movie (2010).en.srt
Movie (2010).en.forced.srt
```

### Subtitles with a different name

After an upgrade, the subtitle of the old version often stays behind. Babelcue still counts it if it is clear
which video it is for:

- the video is the only one in its folder, or
- it is the only one in the folder for the same movie and year, or for the same episode.

The page of the file then asks you to check that it fits, and says what to rename it to. It also tells you if
a subtitle has lines after the end of the video, because it is then probably for another version.

To go through all of them, choose **Subtitle with a different name** on the Titles page.

If several videos could be the right one, such as two versions of a movie, the subtitle is not counted, and
the page of each says so.

!!! note "Not in subfolders"

    Files in subfolders, such as `Subs/`, are not looked at.

## Names of movies and shows

Titles come from the names of folders and files. These work best:

``` { .text title="Names that work" }
Movie (2010).mkv
Show/Season 01/Show S01E02.mkv
```

Anything else is listed as Unsorted, by folder.

## Filters

!!! note "The list is exact, the numbers beside the filters may not be"

    With several filters on, those numbers can count a series whose matching properties belong to different
    episodes.
