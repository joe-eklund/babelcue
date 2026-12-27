# How scans work

A scan has up to three steps. You can use the results of each while the next one runs.

## 1. Find files

Babelcue goes through your folders and compares the size and date of every file with the last scan. Only new
and changed files go on to the next step. If a library is empty or can't be read, nothing in it is marked as
gone, because that is what an unmounted disk looks like.

Trailers named like `Movie (2010)-trailer.mkv` are skipped, and [you can skip more](settings.md#your-library).
Links to other folders (symbolic links) are not followed.

## 2. Read the tracks

For each new or changed file, Babelcue reads which audio and subtitle tracks it has. It also looks at
subtitle files next to the video. This is a quick look at a small part of the file.

## 3. Count subtitle lines

A track with far fewer lines than the others in its language is probably forced. Most files say how many
lines each track has. If one doesn't, and it has several tracks in one language, Babelcue counts:

- **From the index inside the file,** if it is an MKV. This usually takes about a second.
- **By reading the whole file,** if there is no index or it leaves lines out. This can take minutes per file.

Whole files are read one at a time, and after everything else. To skip this step, set
`COUNT_PACKETS_ENABLED=false`. Such files then keep the status they have without it.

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

To read at full speed all the time, set `GIVE_WAY=false`. Other programs, such as a media server, may then
stutter.

## Pause and rescan

- **Pause** stops all reading until you press **Continue**, even after a restart. A file that was being read
  completely starts over.
- **Rescan** looks for changes now. Babelcue also does this by itself every 6 hours; the overview shows when.
  The time counts from the end of the last scan, once every file it found is read.
  `SCAN_INTERVAL_MINUTES` [changes that](settings.md#scans).
