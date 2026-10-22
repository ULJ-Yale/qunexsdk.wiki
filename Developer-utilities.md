# Developer utilities and classes

QuNex ships a number of reusable classes and helper utilities that developers can build
on when writing new commands, rather than re-implementing the same logic each time. This
page collects them. It is intended to grow as more shared building blocks are documented.

# The logging classes

QuNex commands report what they did through a log object, which collects the
report as the command works and hands it on when the command is done. The
classes live in `python/qx_utilities/general/log/`, and they divide the job in
three: one set describes what a report says, one owns the files it is written
to, and one decides whether and where anything is written at all.

| Class or helper | What it provides |
|---|---|
| `ReportLog` | The report itself: the level methods (`step`, `detail`, `warning`, `error`, `info`, `blank`, `raw`), nesting (`section`, `indent`, `depth=`), a failure count derived from the errors recorded on it, and the `(session_id, summary, failed)` status read off it. Used by per-BOLD and per-group executors, study-level commands, and utility commands |
| `SessionLog` | A `ReportLog` for a command working on one session. It writes the session header as it is created, adds the closing footer at `finish()`, and carries the session id. Used by session- and subject-level processing commands |
| `log_or_console(_log)` | The caller's log, or — when there is none — a stand-in that echoes to the console, so that a function reached from both kinds of caller keeps one body |
| `RunContext` | One per `qunex` invocation: the run's log folder, its single runlog, the closing manifest, and the status record `--logstatus` asks for |
| `ComContext` | One comlog: the record of a single external call. It creates the file as `tmp_…`, renames it to `done_`, `error_` or `incomplete_` on close, and offers its open handle for `subprocess` |
| `LogSettings`, `resolve_logging()` | The resolved logging configuration for one invocation, folded from the built-in defaults, the user and study settings files, the command's registry declaration, and the command line |

Both contexts stay usable when logging is switched off — the writes are dropped —
so a command can record its report without asking whether anyone is listening.

## The report methods

A call site states what a line is, and the log renders the marker and the indent
that belong to it. The comment after each call below is the line it produces.

``` python
import qx_utilities.general.log as gl

# a session log writes its header — session id, start time, pipeline name
log = gl.SessionLog(sinfo, options, "My pipeline")
# a utility command instead receives its log, and opens with:
# log = gl.log_or_console(_log)

log.info("Processing 3 BOLD runs.")  # Processing 3 BOLD runs.
log.blank()  # a blank line

log.step("checking the data")  # ---> checking the data
log.detail(f"found {path}")  #      ... found /studies/...
log.warning(
    "no fieldmap, using the default"
)  # ---> WARNING: no fieldmap, using the default
log.error(f"{path} does not exist!")  # ---> ERROR: /studies/... does not exist!

with log.section("preparing the BOLD runs"):  # ---> preparing the BOLD runs
    log.detail("bold 1: rest")  #           ... bold 1: rest
    # the block is indented under the heading

log.action("Running", "FSL feat", options["run"])
# ---> Running FSL feat
# ---> Test running FSL feat   (under --test)

log.pipeline_command(command)  # the assembled call, framed, one flag per line
log.raw(str(errormessage))  # verbatim: a tool's output, an exception's text

log.blank()  # a blank line
log.rule()  # a full width rule, always the same width
log.rule(char=".")  # a lighter division, for a block inside the report

return log.finish("My pipeline completed")  # the summary, and the log itself
```

`log.error()` does more than choose a marker: it adds to the log's error count,
which is what decides the session's status, what the run's closing manifest
reports, and the exit status of the `qunex` process. So a failure is best stated
with `error()` rather than described inside a `step()` or an `info()`.

The rules that go with these methods — where a command's log comes from, why the
parameter is spelled `_log`, what a processing command returns, and the pitfalls
worth knowing — are on the [Logging](Logging) page, with the whole picture in
[The QuNex logging whitepaper](Whitepaper-Logging).

# The `SessionList` class

When QuNex reads the sessions listed in a batch file, it returns them as a `SessionList`
(defined in `python/qx_utilities/general/batch_io.py`). A `SessionList` is a light subclass of
Python's list (`UserList`), so it behaves exactly like a list of session dictionaries —
you can iterate over it, index it, and pass it around as usual. On top of that, it offers
a handful of convenience methods for the operations that commonly come up when working
with sets of sessions: filtering, grouping, and pulling out values. These are used both
internally by QuNex (for example, subject-level processing groups the sessions with
`group_by_key("subject")`) and in command code.

The available methods:

| Method                          | Returns                                                             |
|---------------------------------|--------------------------------------------------------------------|
| `filter_by_key(key, value)`     | A new `SessionList` of the items where `key` matches `value`. `value` may be a comma-separated list, and values may use glob patterns (`*`, `?`, `[abc]`). |
| `filter_by_string(filter)`      | A new `SessionList` selected with `<key>:<value>` pairs joined by `\|` (OR) or `&` (AND) — one operator type at a time. Values are treated as globs. |
| `get_list_by_key(key, sep=",")` | The unique values found for `key`, as a separator-joined string; pass an empty `sep` to get a Python list instead. |
| `group_by_key(key)`             | A list of `SessionList`s, one for each distinct value of `key`.    |
| `have_key(key)`                 | A new `SessionList` of the items that have a non-empty value for `key`. |
| `dont_have_key(key)`            | A new `SessionList` of the items that are missing `key` or have it empty. |
| `copy()`                        | A deep copy of the `SessionList`.                                  |

Because the filtering and grouping methods return new `SessionList`s, they can be chained
and combined naturally:

```python
# all sessions in the "patients" group that have a rest BOLD
patients = sessions.filter_by_string("group:patients&task:rest")

# the distinct subjects present in the list
subjects = sessions.get_list_by_key("subject", sep="")

# process each subject's sessions together
for subject_sessions in sessions.group_by_key("subject"):
    ...
```

To obtain a `SessionList` in the first place, call `gc.resolve_sessions()` — the single
entry point for "which batch file, which sessions", which also returns the parameters the
batch file's header states:

```python
import qx_utilities.general.core as gc

sessions, header = gc.resolve_sessions(
    batchfile=options["batchfile"],           # the path to the batch file
    sessions=options["sessions"],             # ids or globs, selecting within it
    filter=options.get("filter"),             # <key>:<value> criteria
    # settled by merge_options: --sessionsfolder, else <studyfolder>/sessions
    sessionsfolder=options["sessionsfolder"],
    command="my_command",                     # named in the error if this fails
)
```

Given a `sessionsfolder`, the folders each session names (`hcp`, `raw_data`, ...) come back
absolute. A session file records them relative to the session's own folder, and they are
resolved against `<sessionsfolder>/<session id>`.

The parsing and selection themselves live in `general/batch_io.py`, which imports nothing
outside the standard library because `bin/qunex_container` carries a spliced copy of it.
The working guide is on the [Invocation](Invocation) page; the whole picture is in
[The QuNex invocation whitepaper](Whitepaper-Invocation).

# The study layout

`python/qx_utilities/general/folders.py`, imported as `gf`, is where the layout of a study
is written down. It imports nothing from QuNex, so anything in the tree can use it.

| Function | Returns |
|---|---|
| `sessions_folder(studyfolder, sessionsfolder, default=".")` | `sessionsfolder` when it is given, else `<studyfolder>/sessions`, else `default`; not made absolute |
| `study_folder(studyfolder, sessionsfolder)` | the study folder, absolute: `studyfolder` when it is given, else the folder `sessionsfolder` is in, else `None` |
| `subjects_folder(studyfolder)` | `<studyfolder>/subjects`, where longitudinal results are kept |
| `processing_folder(studyfolder)` | `<studyfolder>/processing`, where batch files and lists are kept |
| `find_study(path)` | the first folder from `path` upwards that carries a `.qunexstudy` (or `.mnapstudy`) marker, or `None` |
| `session_relative(path, session_folder)` | how a session file records `path`: relative to the session folder when it is inside it, absolute when it is not |
| `resolve_session_folders(record, session_folder)` | the record, its folder fields (`gf.SESSION_FOLDER_FIELDS`) made absolute against the session folder; an absolute value is left as it is |
| `resolve_sessions_folders(sessions, sessionsfolder)` | the same for every record, each against `<sessionsfolder>/<session id>` |

A processing command needs little of it: `options["studyfolder"]` and
`options["sessionsfolder"]` arrive settled, and the command reads them as they are. A
utility command, which can also be called from python, resolves its own:

```python
import qx_utilities.general.folders as gf


def my_utility(sessionsfolder=None, overwrite="no", studyfolder=None):
    # the sessions folder named, else the study's, else the current folder
    sessionsfolder = gf.sessions_folder(studyfolder, sessionsfolder)

    # the folders found in the study, never derived from the sessions folder by hand
    processing = gf.processing_folder(gf.study_folder(studyfolder, sessionsfolder))
    ...
```

`studyfolder` goes last in the signature, so positional callers keep working. A session
file records the session's folders relative to it, so the writer uses `session_relative`
rather than `os.path.abspath`:

```python
# `hcp: hcp` for a folder inside the session, an absolute path for one outside it
print("hcp:", gf.session_relative(hcp_folder, session_folder), file=sout)
```
