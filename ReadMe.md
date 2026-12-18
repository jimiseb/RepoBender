# RepoBender

RepoBender is a Python desktop app for exploring Git history and seeing how your checked-out commit relates to local and remote branches. It draws commits as cards with a subject, author, date, and short SHA. Arrows point upward from parent commits to newer commits, and branches and merges connect across lanes. The trunk's first-parent history uses the leftmost lane. RepoBender visualizes the repository; it does not commit, merge, or push changes.

## Getting started

You need Python 3.10 or newer with Tkinter and Git on your `PATH`. Pillow is optional for running the app: it smooths commit-card edges and is required to regenerate the Windows icon.

From the RepoBender folder, run:

```powershell
python repobender.py
```

At startup, click **Browse** and select the Git working tree folder, then click **Open repository**. By default, RepoBender fetches remote updates. Fetching updates remote-tracking refs; it does not push or change your checked-out files. Clear the fetch checkbox to work from existing refs without contacting the remote. If fetching fails, the status bar warns that the available remote-tracking refs may be stale.

## Exploring the graph

| Control | Action |
| --- | --- |
| Ctrl + mouse wheel | Zoom around the cursor. The current zoom level appears below the graph. |
| Left-click and drag | Pan horizontally and vertically, including when starting on a commit card. |
| Mouse wheel / Shift + mouse wheel | Scroll vertically / horizontally. Both scrollbars are also available. |
| Click a commit card | Open details including the full SHA, parent SHAs, and any refs at that commit. |

- **Red border:** The local `HEAD`, or the commit currently checked out.
- **Green border:** The selected trunk tip. If it is also local `HEAD`, both markers appear.
- **Dashed card border:** The commit is reachable locally but not from any available remote-tracking branch. This can indicate a pending push, but cached or incomplete refs do not prove the commit is absent from the server.
- **Dashed connector:** The line crosses another connector. It does not indicate push status.

To see where your working tree stands, start at the red `HEAD` card and follow its lane. Check the heading for the checked-out branch and its upstream. For example, `2 ahead / 1 behind origin/main` means the local branch has two commits the upstream does not have, and the upstream has one the local branch does not have. These counts are specific to that upstream, while dashed borders consider all available remote-tracking branches. With no remote configured, local commits are dashed because there is no remote-tracking history to compare against.

## Saving and exporting

- **Save graph** writes a `repo_name.repo-bend` snapshot in JSON format. A saved snapshot is a record of the graph at that time, not a live repository view.
- **Open new repository** opens another working tree. In the same dialog, **Open saved graph** loads a `.repo-bend` snapshot without fetching. To refresh a live graph, reopen its working tree with fetching enabled.
- **Export graph** writes the entire graph as an SVG, regardless of the current zoom or scroll position.

## Updating the logo

`Images/RepoBender_logo.png` is the source. On Windows, the app loads `Images/RepoBender.ico`, so keep the `.ico` file alongside the PNG. Changing the PNG alone does not change the Windows icon.

1. Replace `Images/RepoBender_logo.png`. A high-resolution PNG with transparent padding and simple shapes works best at small sizes.
2. If Pillow is not installed, run `python -m pip install Pillow`.
3. Close RepoBender, then run `.\pre_build.cmd --run` from the RepoBender folder to regenerate the icon and launch the app. To regenerate without launching, run `.\pre_build.cmd` or `python generate_icon.py`.

The generator keeps multiple sizes in the `.ico`, from 16x16 through 256x256. RepoBender supplies Windows with at least a 48x48 source for the taskbar and a separate icon sized for the title bar. Windows controls the actual display size, and some image viewers may show only a small frame from the `.ico`; open the original PNG to inspect the full-size logo. If a pinned taskbar entry still shows the old logo after restarting, unpin it and pin the running RepoBender entry again.
