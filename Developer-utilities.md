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
| `RunContext` | One per `qunex` invocation: the run's log folder, its single runlog, the closing manifest, and the status record `--logstatus` asks for. Besides the command and its settings it takes `name`, what the runlog is filed under (`Log-<name>-<timestamp>.log`; `run_recipe_<recipe>` for a recipe, while the header still echoes the command); `logfolder`, the folder the entry point decided with `gf.run_folders` and handed in; and `startfolder`, the folder the run was started in, where its scheduled jobs start |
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
# ---> [TEST] Running FSL feat   (under --test)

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

The parsing and selection themselves live in `general/batch_io.py` (`bio`), which imports
nothing outside the standard library because `bin/qunex_container` carries a spliced copy
of it. It also holds what the launcher does on the host before a run starts:

| Name | What it provides |
|---|---|
| `run_path(path, base=None)` | a path a run is given, made absolute: `~` and variables expanded, a relative one taken from `base` (the study) or the current folder. An empty value and a flag (`True`) come back as they are |
| `anchor_command_line(args, command=None, study=None)` | `(args, study)`: what a command line names that is read before the run knows every study it may name, made absolute — `studyfolder` and `logstatus` from the current folder; `batchfile`, a `.list` given to `sessions` and `recipe_file` from the study the command line names, else the folder a `sessionsfolder` it names is in, else `study`, else the current folder |
| `CREATES_STUDY` | `create_study`, `manage_study`, `copy_study`, with the deprecated `createStudy` and `manageStudy` the launcher is given as typed: their `--studyfolder` is the study they create, so they take everything from the current folder |
| `LIST_FILE`, `READ_EARLY` | the shape of a `--sessions` that names a `.list` file; the files read early, `batchfile` and `recipe_file` |
| `unset_patterns`, `is_unset`, `without_unset` | what `--unset_batch_header_parameters` and `--unset_batch_session_parameters` take out; re-exported by `commands_support`, whose `header_without_unset(header, args, command)` filters a header twice around the deprecated-name remap for `gmri` and for `run_recipe` called on its own |
| `bash_post_exports(bash_post, environ=None)` | what the `export` statements of shell code run before a command set — `qunex_container`'s `--bash_post`, a scheduled run's `--bash` — as far as can be told before it runs: literal values, `$NAME`, `${NAME}` and a leading `~`, in statements that surely run in that shell |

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

It is also where a run is placed: which study it is in, which folder it takes its relative
paths from, and where it logs. `run_folders` is the one rule every entry point follows —
`gmri` (through `general/placement.py`), `run_recipe` called on its own, the container
launcher on the host through its spliced copy, and `bin/qunex.sh` through
`gmri log_folder`.

| Function | Returns |
|---|---|
| `run_folders(name, tiers, timestamp, settings=None, cwd=None, home=None, creating=False)` | a `Placement(name, studyfolder, known, base, logfolder, settings)`, from the tiers highest first — the command line, the recipe file's run wide parameters, the batch file header. `settings` is a callable given the study that returns the resolved logging settings; `creating` is whether the command creates the study it names |
| `run_name(command, args=None)` | what a run is filed under: the command, by the name it has now (`current_command`), `run_recipe_<recipe>`, or `run_recipe_steps` for `--steps` without a recipe file |
| `DEPRECATED_COMMANDS`, `current_command(command)` | QuNex's renamed commands, `{new: [old, ...]}`, which `commands_support.deprecated_commands` takes and adds the extensions' to; and the name a deprecated one has now, in any case, so the launcher files a run as `gmri` does |
| `placement_parameters(*tiers)` | the parameters that place a run (`PLACEMENT_PARAMETERS`), each from the first tier that states it: a deprecated name counted as the name it has now, a blank value as not stated, `~` and `$VAR` expanded |
| `run_study(stated, cwd=None)` | `(study, known)`: the named study, else the folder a named sessions folder is in — known; else the study marked at or above a log, source or session folder or reference the run names, else at or above the current folder — not known; else `(None, False)` |
| `study_exists(folder)` | whether a study exists: a folder holding something other than QuNex's logs (`logs`, or `processing` with nothing but `logs` in it) |
| `path_base(study, known, creating=False)` | the folder a run takes its relative paths from: a known study that exists and that the command does not create; `None` for the current folder |
| `log_folder(name, timestamp, stated, study, known, layout="default", outside_study="home", cwd=None, home=None, creating=False)` | the log folder: a `logfolder` stated (a relative one from `path_base`, else the current folder), else `<study>/logs/<timestamp>_<name>` (`<study>/processing/logs` under `legacy`), else `<outside>/<timestamp>_<name>` |
| `outside_folder(outside_study="home", cwd=None, home=None)` | the folder runs outside a study log in: `~/qunex_logs`, the current folder, or a path |
| `recipe_parameters(recipe_data, recipe)` | the run wide parameters of a parsed recipe file: `global_parameters` overridden by the recipe's `parameters`, less what it unsets, labels as written |
| `recipe_placement(recipe_data, recipe, environ=None)` | `(parameters, unresolved)`: the recipe file's tier of `run_folders`, its labels injected from `environ`; a parameter whose label can not be resolved is left out and named in `unresolved` |
| `inject_labels(value, environ=None)` | `value` with its `{{$NAME}}` labels replaced from `environ`; `PlacementError` on a label it does not hold |
| `placement_settings(*sections)` | `LogPlacement(layout, outside_study)` from the `logging:` sections of the settings files, the user's first; `PlacementError` on a value QuNex does not take |
| `user_settings_files(home=None)` | the user settings files that exist, of the places one is accepted in |

The module stays standard library only and imports nothing from QuNex, `batch_io`
included: `qunex build_qx_container` splices both into the launcher, into one namespace.
`general/placement.py` is how `gmri` applies the rule, and is not spliced:

| Function | What it does |
|---|---|
| `anchor(command, args)` | `(anchored, recipe, recipe_named, study)`: the command line anchored, and for `run_recipe` the recipe file read once — its tier, and the study it names when the command line names none; a sessions folder the command line names without a study is taken from the study the recipe names |
| `warn_read_early(typed, study, start, notes=None)` | warns, before they are read, about a batch file, list or recipe file that names something in the start folder and nothing in the study |
| `without_unset(header, args, command)` | `(header, unset)`: the batch file header less what the run unsets, filtered twice around the deprecated-name remap (`gcs.header_without_unset`) |
| `run_environment(args)` | the environment a recipe's labels are resolved in: for a run given `--scheduler`, this one with what its `--bash` exports (`bio.bash_post_exports`); None otherwise |
| `hand_on_folders(options, given)` | hands the folders `merge_options` settled, absolute, to each dictionary in `given` that names them |
| `for_jobs(command, args, options, placement)` | the command line a scheduled job is handed: `args` with the study and sessions folder the run settled, absolute, when the run knows its study and the command line does not name them — not for `run_recipe` (its command line overrides every step) nor a command that creates its study |
| `place_run(command, args, batch_header, timestamp, qx_command=None, recipe=None)` | the `Placement`, from the tiers `gmri` knows, with the logging settings resolved for the placed study |
| `work_in_study(command, placement, typed, start, scheduled=False, notes=None)` | `(moved, workfolder)`: warns about values that name something only in the start folder, or about a study that does not exist yet, and enters `placement.base` — never for `run_recipe` |
| `enter(folder, notes=None)` | the one `os.chdir` in QuNex besides the one `gmri.runCommand` returns with; `True` when the folder changed |
| `same_folder(a, b)`, `misplaced(given, base, start, skip=())`, `warn_misplaced(values, base, start, notes=None)`, `warn(text, notes=None)` | the comparisons and the warning behind the two above; `work_in_study` skips `gcs.extra_parameters` and `session`, which are ids rather than paths. Every warning goes to stderr, before the runlog exists, and is added to `notes` when a list is given: `gmri` passes one and writes it into the runlog after its header |
| `print_log_folder(args)` | `gmri log_folder --command=<command> [--timestamp=<stamp>] [<parameters>]`: prints the folder such a run logs in, last |

`recipe.recipe_folders(recipe_file, recipe, environ=None)` is the recipe file's tier as `gmri`
reads it: `gf.recipe_placement` with its labels injected from `environ` (`run_environment`),
an unresolvable label warned about and left out, the study and the sessions folder settled
absolute, and `{}` without a readable file. `run_recipe` called on its own, with no log
folder handed in, places itself from the call, the recipe and the header of the batch
file the call names, as `gmri` does.

A processing command needs little of it: `options["studyfolder"]` and
`options["sessionsfolder"]` arrive settled, and the command reads them as they are. A
command also runs in its study folder when the run knows its study, so it resolves a
relative path the user gives against the current folder and nothing else. Never join a
user path to the study yourself: `gmri` has already entered it when the run names it, and
when the run names neither folder the path is meant from the current folder, which the
study is not. A utility command, which can also be called from python, resolves its own
folders:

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
