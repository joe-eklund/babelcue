---
icon: lucide/list-plus
---

# Fill and manage your index

Everything here is on the admin page of [your own index](run-your-own-index.md), at `/admin`.

## Where to begin

=== "Start empty"

    Choose **Add a title**, enter a movie or show, and report what you know about it. Only what you add is in
    your index.

=== "Start with the community sheet"

    Choose **Import the sheet**. This takes over about 2,000 titles from the
    [Forced Subtitles sheet](https://docs.google.com/spreadsheets/d/1nAMVVnmk3vSaUiuFXcN7D0R69FHIP4tfIkTdThTkXEk),
    which volunteers have kept for years. Your index names it as the source.

## Say whose index it is

Under **About this index**, you can give your index a name and say who runs it. You can also add to the Privacy page,
such as where your server is and what it logs. All of it is optional.

## Say what a title needs

Search for a title and open it. While you are signed in, you can **verify** it there: you then decide the answer,
whatever the reports say. **Edit** opens a page with the rest:

| On that page | You can |
| --- | --- |
| **Add your report** | Say whether it needs forced subtitles, in which languages and from when |
| **Correct** | Put a report right, also one from the sheet |
| **Hide this title** | Take it off the website without deleting it |

You can undo all of this later.

## Use the sheet your way

- **Check for changes:** nothing changes by itself. You see what is different, and use or ignore each change.
- **Hide its data:** visitors, the API and the download then only have what you reported or verified. You can show
  it again at any time.
- **Remove its data:** this deletes it, with your corrections. What you reported or verified stays.

If the sheet can't be read, the admin page says why, and your index keeps working.

## Tell visitors something

Under **Announcement**, you can show a message at the top of every page, for as long as you like.

## Let others use it

Every index has an API and a download of everything, at `/api`. Babelcue will be able to use
[any index](babelcue-and-index.md#how-they-will-work-together), including yours.
