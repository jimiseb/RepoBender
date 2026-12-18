# RepoBender — application information

## 1. Functional description

RepoBender is a Python/Tkinter desktop application that visualizes the commit history of a Git repository. At startup it asks you to choose a Git working-tree folder, scans the repository with the Git command-line client, and draws the history as a graph of commit cards connected by arrows.

The graph is oriented with time flowing upward: older commits are near the bottom, newer commits are near the top, and each arrow points from a parent commit to its child. The selected trunk history occupies the leftmost lane. Other branches are placed in additional lanes, and a lane can be reused after that branch interval ends. Branch labels are shown at forks, and merge commits are connected to all of their parents.

Each commit card shows:

- the first words of the commit message;
- the author name;
- the author date (`YYYY-MM-DD`);
- the first 10 characters of the commit SHA;
- `LOCAL HEAD` and/or `TRUNK TIP` badges when applicable;
- a branch or remote-tracking ref name when a ref points at that commit.

Clicking a commit card (without dragging) opens a details dialog with the full subject, author, date, full SHA, parent SHAs, and all refs pointing at that commit.

### What RepoBender reads from Git

RepoBender uses the local Git installation found on `PATH`. It reads:

- all local branch refs (`refs/heads/...`);
- all remote-tracking refs (`refs/remotes/...`);
- the checked-out `HEAD` and current branch, if any;
- the current branch's configured upstream, if any;
- commits reachable from those refs and from `HEAD`, including parent relationships.

By default, the open dialog has **Fetch remote updates before scanning** enabled. RepoBender then runs a fetch for all remotes with pruning of stale remote-tracking refs. Fetching updates only remote-tracking information; it does not push, commit, merge, switch branches, or modify the working tree or index.

The “trunk” is selected automatically. RepoBender prefers each remote's `HEAD` target, then a remote `main` or `master` (`origin` is considered first), then the local `main`/`master`, the current branch, or another available ref.

### How local alignment is represented

The heading above the graph shows the checked-out branch and, when an upstream is configured and available, how many commits it is ahead of and behind that upstream. For example, `2 ahead / 1 behind origin/main` means that the checked-out local branch has two commits not on `origin/main`, while `origin/main` has one commit not on the local branch.

The ahead/behind counts refer specifically to the checked-out branch's upstream. The dashed card borders use a broader comparison:

- A **dashed border** means the commit is reachable from `HEAD` or a local branch but is not reachable from any available remote-tracking branch. With a current fetch, this usually indicates commits that have not been pushed yet. If remotes are unavailable or their tracking refs are stale, treat this as provisional.
- A **solid border** means the commit is also reachable from at least one available remote-tracking ref, or is not part of the local-only set.
- A **red border** marks the local `HEAD` commit currently checked out.
- A **green border** marks the current tip of the selected trunk.
- If the same commit is both local `HEAD` and the trunk tip, it receives both indications.
- A **dashed connector** has a different meaning: it indicates that the connector crosses other connectors. It does not indicate push status.

If no upstream is configured, RepoBender still shows the local-only commits with dashed borders, but it cannot show branch-specific ahead/behind counts. In a repository with no remotes, local-history commits are dashed because there is no remote-tracking history to compare them with. Uncommitted working-tree changes are not represented as commits and therefore do not appear as cards.

### Saved graphs and exports

The toolbar provides three actions:

- **Save graph** writes the current snapshot to a `repo_name.repo-bend` file. Despite the custom extension, the file is human-readable JSON (format version 1). It stores the folder path, repository name, commits, refs, `HEAD`, branch, upstream, trunk, ahead/behind counts, local-only commits, and remote-refresh status at the time it was saved.
- **Open new repository** opens the repository-selection dialog again. From there you can select another working tree or load a saved `.repo-bend` graph. A saved graph is a static snapshot and is not refreshed from Git.
- **Export graph** writes the complete graph as an SVG image. The export includes the whole history regardless of the current window size, scroll position, pan position, or zoom level.

RepoBender is a visualization tool only: it does not create commits, merge branches, push changes, or edit repository files.

## 2. How to use it to explore the graph

### Start RepoBender and open a repository

Python 3.10 or newer, Tkinter, and Git on `PATH` are required. Pillow is optional for running the graph (it enables smoother commit-card edges), but it is required when regenerating the Windows icon.

From the RepoBender folder, run:

```powershell
python repobender.py
```

When the **Open repository** dialog appears:

1. Type or paste a working-tree path, or click **Browse...** and select the folder.
2. Leave **Fetch remote updates before scanning (does not push)** checked to update remote-tracking refs before drawing the graph. Uncheck it to use the refs already stored locally without contacting remotes.
3. Click **Open repository**.

You can also select a subfolder inside a Git working tree; RepoBender resolves it to the repository top level. To reopen a previously saved snapshot instead, click **Open saved graph...** in the same dialog and choose the `.repo-bend` file. To refresh a saved live view later, reopen the original working tree with fetching enabled.

If a fetch fails—for example because the network or remote is unavailable—RepoBender still displays the graph from the remote-tracking refs that are already available, and the status bar warns that those refs may be stale.

### Read the graph

A useful starting point is the red `LOCAL HEAD` card. From there:

- Follow arrows **downward** to see its ancestors and the branch history that produced it.
- Follow arrows **upward** to see descendants such as later commits, merges, or branch tips.
- Read the heading for the checked-out branch and its upstream ahead/behind state.
- Look for dashed card borders to find local commits that are not present in any available remote-tracking branch.
- Look for the green `TRUNK TIP` badge to identify the current end of the selected trunk.
- Use branch and ref labels beside cards to identify local branches and remote-tracking branches.
- Click any card to inspect its full SHA, parents, and refs.

Remember the distinction between the two dashed styles: **dashed card borders** concern local/remote reachability, while **dashed connectors** only show where a line crosses other connectors.

### Move around the graph

The application window can be moved and resized using the normal operating-system title bar and borders. When the graph is larger than the visible area, use the scrollbars or the mouse controls:

| Control | Effect |
| --- | --- |
| Left-click and hold, then move | Pan the graph horizontally and vertically. Panning also works when the drag starts on a commit card. |
| Ctrl + mouse wheel | Zoom in or out around the cursor. The supported range is 35% to 300%; the current percentage is shown below the graph. |
| Mouse wheel | Scroll vertically. |
| Shift + mouse wheel | Scroll horizontally. |
| Scrollbars | Scroll horizontally or vertically. |
| Click a commit card without dragging | Open the commit-details dialog. |

Dragging is recognized after a small movement threshold, so a deliberate drag pans the graph instead of opening a card, while a simple click still opens the details.

### Work with the current graph

- Use **Save graph** when you want a reopenable record of the repository state at that moment.
- Use **Open new repository** to inspect a different working tree or load a saved `.repo-bend` snapshot.
- Use **Export graph** to save a complete SVG suitable for documentation or sharing. The SVG always contains the full graph, even if only part of it is currently visible.

## 3. Tips about updating the logo

### Which files are involved?

| File | Role |
| --- | --- |
| `Images/RepoBender_logo.png` | The editable source logo. |
| `Images/RepoBender.ico` | The Windows icon actually loaded by RepoBender. Changing the PNG alone does **not** update the running app or its Windows icon. |
| `generate_icon.py` | Converts the PNG into a multi-resolution `.ico`. |
| `pre_build.cmd` | Regenerates the `.ico`; with `--run`, it also launches RepoBender. |

Do not delete `Images/RepoBender.ico` on Windows: RepoBender loads the title-bar and taskbar icons from it. The `.ico` contains frames at 16, 20, 24, 32, 40, 48, 64, 128, and 256 pixels, ordered with the 256×256 frame first so that previews that show the first frame remain sharp.

### Update procedure

1. Replace `Images/RepoBender_logo.png` with the new logo, keeping exactly that file name.
2. If Pillow is not installed, install it once with:

   ```powershell
   python -m pip install Pillow
   ```

3. Close any running RepoBender instance.
4. From the RepoBender folder, regenerate the icon:

   ```powershell
   .\pre_build.cmd
   ```

   Or regenerate the icon and launch the app immediately:

   ```powershell
   .\pre_build.cmd --run
   ```

   Running `python generate_icon.py` directly has the same regeneration-only effect.

5. Restart RepoBender if it was already running; icons are loaded at startup, so an already-open window keeps the old icon.

### Design and troubleshooting tips

- Use a high-resolution, preferably square or transparent PNG. The generator centers and pads non-square artwork onto a transparent square canvas.
- Use bold shapes and strong contrast. Fine lines, small text, and subtle gradients tend to disappear at 16×16, 20×20, and 48×48 sizes.
- Keep the important artwork away from the extreme edges so it remains legible after padding and scaling.
- On Windows, RepoBender gives the shell a source icon of at least 48×48 and also supplies an icon sized for the title bar. Windows still chooses the actual display size based on the taskbar, display scaling, and system settings; for example, a 16×16 display slot will always show a small icon, even though a sharper 48×48 source was supplied.
- If an image viewer shows a tiny, pixelated preview, it may be displaying only a small frame stored inside the `.ico`. Open the original PNG to judge the full-resolution artwork, and verify that the `.ico` contains the larger frames (the generated file includes sizes up to 256×256).
- If the taskbar still shows the old logo after restarting, unpin the old RepoBender entry and pin the relaunched app again; Windows may retain the cached pinned icon.
- Treat the PNG as the canonical source: manually editing only the `.ico` will be overwritten the next time `pre_build.cmd` or `generate_icon.py` is run.
