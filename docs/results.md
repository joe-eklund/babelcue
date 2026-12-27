# Results and statuses

## Which subtitle you need

This depends on the languages you understand, which you set with
[`MY_LANGUAGES`](settings.md#your-library).

| The video has | You need |
| --- | --- |
| Audio in one of your languages, even if it is not the default | A forced subtitle in that language, for the foreign parts |
| No audio in your languages | A full subtitle in one of them, marked as forced or not |

With several languages, the first one in your list that the video has audio in counts, unless its default
audio is already one of them. Subtitles in other languages are never reported as missing.

### If you prefer the original audio

Say a movie is in Chinese and also has an English dub. Babelcue expects you to watch the dub, so it looks for
a forced English subtitle. If you would rather watch it in Chinese, set `PREFER_ORIGINAL_AUDIO=true`. Then
you need a full English subtitle, and a forced one is not enough.

| English subtitles in the file | Normally | With `PREFER_ORIGINAL_AUDIO=true` |
| --- | --- | --- |
| None | Missing | Missing |
| Only a forced one | OK | Missing |
| Only a full one | Derivable | OK |
| Both | OK | OK |

Babelcue takes the default audio track for the original. If the dub is the default, it still goes by the dub.
Videos whose default audio is in one of your languages are not affected.

## What the statuses mean

| Status | Meaning | What helps |
| --- | --- | --- |
| **Fixable** | A track looks forced, by its title or because it is much smaller than the others, but is not marked | Mark it as forced |
| **Derivable** | There is a full text track that a forced one could be made from | Find a forced subtitle, or make one |
| **Missing** | There is no subtitle in your language | Find a subtitle |
| **Image only** | There are only image subtitles (PGS or VobSub), and none is marked as forced | Find a text subtitle |
| **Unknown** | The language of the audio is not labeled | Set the main language |
| **Error** | The file could not be read | Check the file |
| **OK** | The subtitle you need exists | Nothing |
| **Not applicable** | You said that it needs none | Nothing |

!!! note "Not every file on the list has a problem"

    Babelcue can't hear yet whether a video has foreign speech at all. A movie that is entirely in your
    language is listed as Derivable or Missing too. Mark it as not applicable, or dismiss it.

Open a file to see its tracks and why it got its status.

## Decide for yourself

**Decide…**, on a title or a file, has four choices. For a title, they apply to all its files, including new
ones. Rescans never undo them, but you can.

| Choice | Use it when |
| --- | --- |
| **Dismiss** | You don't want to see it under Needs attention. Its status stays |
| **Not applicable** | It has no foreign dialogue, so nothing is needed |
| **Set status** | Babelcue got it wrong |
| **Set main language** | The language of the audio is missing or wrong |

## Subtitle files next to a video

They count if they have the same name as the video and a language code. Add `forced` for a forced one:

```
Movie (2010).mkv
Movie (2010).en.srt
Movie (2010).en.forced.srt
```

Files in subfolders, such as `Subs/`, are not looked at.

## Names of movies and shows

Titles come from the names of folders and files. These work best:

```
Movie (2010).mkv
Show/Season 01/Show S01E02.mkv
```

Anything else is listed as Unsorted, by folder.

## Filters

With several filters on, the numbers beside the filter options can count a series whose matching properties
belong to different episodes. The list itself is exact.
