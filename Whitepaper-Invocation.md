# The QuNex invocation whitepaper

### From a command line to a running command

[TOC]

Between the moment you type `qunex hcp_pre_freesurfer …` and the moment that
command's Python function is called, QuNex has to answer three questions: **which
command** is being run, **which sessions** it is being run over, and **what value
every one of its parameters has**. This paper is about how those three answers are
found.

It is written for developers who are about to write, extend or debug a QuNex
command, and it assumes no previous acquaintance with the dispatch code. It starts
at the shell prompt, follows one invocation through to the function call, and ends
with what a command author has to do to take part.

Two shorter documents sit alongside it. [Command registry and command
types](Command-registry) describes how a command is registered and what a command
type means. [Developer utilities and classes](Developer-utilities) lists the classes
themselves. The companion paper [The QuNex logging
whitepaper](Whitepaper-Logging) picks the story up where this one ends: this paper
takes you to the point where a command is called, and that one describes what it
writes while it runs.

Everything described here is the Python implementation. The shell front end and the
container launcher have parts to play and are described where they do, but every
decision about sessions and parameters is made in Python, in one place.

---

# 1. The shape of the problem

A QuNex invocation carries three kinds of information, mixed together on one
command line.

**Which command.** The first word. The registry turns it into a `qx_command`
entry, which knows the command's language, its type, the arguments in its
signature and the options its documentation declares.

**Which sessions.** Three parameters answer this, and they divide the job cleanly
between them:

| Parameter | What it says |
|---|---|
| `--batchfile` | the path to the batch file — where the sessions and the study's parameters are read from |
| `--sessions` | which of those sessions to act on, by id or by glob pattern |
| `--filter` | which of those sessions to act on, by a `<key>:<value>` pair of the session's own entry |

The sessions themselves are folders in the sessions folder,
`<sessionsfolder>/<session id>`. `--studyfolder` names the study, and the sessions
folder is its `sessions` folder unless `--sessionsfolder` names another one.
Sections 4 to 6 follow how the two are settled and how a session's own folders are
read against them.

**What every parameter is set to.** A value can be stated in five different
places, and they form a fixed order of precedence. Section 5 is about that order.

The rest of this paper follows those three answers being found, in the order the
dispatcher finds them.

---

# 2. Two entry points and one dispatcher

## `qunex` — the shell front end

`bin/qunex.sh` (reachable as `qunex`, `qx` and `bin/qunex`) is what a user
normally types. It sets the environment up, answers `--version`, `--help` and
`--envsetup` itself, remaps a deprecated command name, and then hands over.

The hand-off is a list. `gmri -available` prints the names of the commands the
dispatcher runs, and the front end forwards anything on that list:

``` bash
# ask the dispatcher which commands it runs
gmri_commands=`gmri -available`
# ...and if the requested command is one of them, forward the whole call
if [[ $is_gmri_command == 1 ]]; then
    qxutil_command_to_run="$1"
    bash_call_execute          # composes and runs `gmri <command> <arguments>`
    exit $?
fi
```

`gmri_commands()` in `python/qx_registry.py` is that list, and it is short to
read:

``` python
def gmri_commands(self) -> List[str]:
    # every registered command, under its name and under every alias it declares
    return [token for c in self.iter() for token in (c.name,) + c.aliases]
```

So the front end forwards every registered command of every language — Python,
MATLAB and Bash alike. The one command it runs itself is `auto_ptx`, which is not
registered: `auto_ptx()` in `bin/qunex.sh` runs the autoPtx scripts in
`bash/qx_utilities/diffusion_tractography_dense/auto_ptx_hcp_extended` (or the
folder `AutoPtxFolder` names) on each session's `hcp` folder, with the protocols
from `qx_library/etc/auto_ptx`. Even that one is placed by the rule
every run is placed by: `bin/qunex.sh` asks `gmri log_folder --command=auto_ptx
…` for the run's log folder (section 6), with the folders, the batch file (taken
from the study, as `gmri` takes it), `--unset_batch_header_parameters` and
`--logfolder` it was given, prints it as `---> Logs: <folder>`, keeps the run's
comlogs and run scripts there, and hands a scheduled job's output to `gmri
schedule` with that folder.

## `gmri` — the dispatcher

`python/qx_utilities/gmri` is where the work happens. It is an ordinary Python
program with no `.py` extension, and it can be called directly:
`gmri hcp_pre_freesurfer --batchfile=…` does exactly what `qunex
hcp_pre_freesurfer --batchfile=…` does. Its `main()` parses the command line into
a dictionary, and `runCommand(command, args)` does everything else. One call is
not a command: `gmri log_folder --command=<command> [<parameters>]` prints the
folder a run of that command would log in (`placement.print_log_folder`), for a
front end that runs a command itself; `gmri log_folder --help` prints that
function's docstring as its usage. `gmri` run with no arguments prints the
general usage, which ends with a short account of where relative paths are
taken from and where the logs go, the same text `bin/qunex.sh`'s `show_usage`
prints.

The parse is deliberately plain — `--key=value` becomes `args["key"] = "value"`,
and a bare `--flag` becomes `args["flag"] = True`:

``` python
for n in range(1, len(args)):
    if "=" in args[n]:                     # --key=value
        k, v = args[n].split("=", 1)
        opts[k.strip("-")] = v
    else:                                  # --flag
        opts[args[n].strip("-")] = True
```

Nothing is interpreted here. Which of those names is a real parameter, what its
default is and what type it should be are all settled further down.

## `qunex_container` — outside the container

`bin/qunex_container` is a different kind of entry point: it runs **outside** the
container, on a login node, in whatever Python the host provides. Its job is to
work out how big the run is, write one or more job scripts, and submit them. Each
job script invokes `qunex` **inside** the container, so every path in this paper is
travelled again there. Section 11 covers what the launcher decides for itself.

---

# 3. The steering parameters, normalised once

Before anything is read, the three steering parameters are put into their
canonical form. This happens in `general/commands_support.py`, in
`normalize_session_parameters`, called from `check_deprecated_parameters` — one
place, for every entry point and every command.

Two legacy spellings are recognised and remapped:

* **`--sessionids`** is an alias of `--sessions`. It is remapped with a warning.
  Giving both, with different values, is an error rather than a silent choice.
* **`--sessions=<path to a batch file>`** is remapped to `--batchfile=<path>`,
  with a warning.

Whether a value is a path is decided from its **shape**:

``` python
def is_batchfile_path(sessions):
    # a session specification is a list; a path is a single item
    if len(sessions.split()) > 1 or "," in sessions or "|" in sessions:
        return False

    # a *.list file is a session specification of its own
    extension = os.path.splitext(sessions)[1].lower()
    if extension == ".list":
        return False

    # what is left is a path if it has a folder component or a file extension
    return os.sep in sessions or extension != ""
```

So a batch file that is not called `*.txt` is recognised, and a session id that
happens to contain `.txt` is not mistaken for a file.

The remap of `--sessions=<batch file>` is a warning rather than an error, for the
user scripts and recipes that still carry that spelling; nothing in the tree uses
it any more. One constant governs it:

``` python
# set to True to make the legacy spelling an error; that is the whole change
SESSIONS_AS_BATCHFILE_IS_ERROR = False
```

---

# 4. `batch_io` — the one parser

`python/qx_utilities/general/batch_io.py` reads batch files and list files and
selects sessions within them. It is the only implementation of that job in the
suite.

## It is a leaf, and deliberately so

`batch_io` imports `fnmatch`, `glob`, `os`, `re`, `collections.UserList` and
`copy.deepcopy` — the standard library and nothing else. It raises its own
`BatchError` rather than using `general.exceptions`.

The reason is `bin/qunex_container`, which cannot import QuNex at all (it runs on
the login node, outside the container) and therefore carries a **spliced copy** of
this file, beside one of `general/folders.py` (section 11).
`python/tests/test_batch_io.py` holds the module to the standard library, so the
rule cannot quietly lapse.

## What it provides

| Name | What it does |
|---|---|
| `read_batch(filename)` | parses a batch file, returns `(session records, header parameters)`, the records' folders as they are written |
| `read_list(filename)` | parses a `*.list` file, returns the session records |
| `select_sessions(records, sessions, filter, sessionsfolder)` | narrows records by session specification and filter |
| `resolve(batchfile, sessions, filter, sessionsfolder)` | reads the source and selects within it — the two above, in one call |
| `SessionList` | the list of session dictionaries, with the filtering and grouping methods |
| `BatchError` | an unreadable or absent file, or a malformed filter |
| `run_path(path, base=None)` | a path a run is given, made absolute: `~` and variables expanded, a relative one taken from `base` — the study — or the current folder |
| `anchor_command_line(args, command=None, study=None)` | the command line with what is read before the study is known made absolute (section 6) |
| `CREATES_STUDY`, `LIST_FILE`, `READ_EARLY` | the commands whose `--studyfolder` is the study they create; the shape of a `--sessions` that names a `.list` file; the files read early, `batchfile` and `recipe_file` |
| `unset_patterns`, `is_unset`, `without_unset` | what `--unset_batch_header_parameters` and `--unset_batch_session_parameters` take out; `commands_support` re-exports them |

The last four rows are here, rather than with the rest of the dispatch, because the
container launcher does the same jobs on the host before the run starts.

`resolve` is the whole of the "which sessions" logic in one readable function:

``` python
# a batch file is read as a *.list file if it has that extension, as a batch
# file otherwise — and only a batch file has a header
if batchfile and batchfile.strip():
    if re.match(r".*\.list$", batchfile):
        records = read_list(batchfile)
    else:
        records, header = read_batch(batchfile)

# a *.list file may also arrive through --sessions: it is the source of the
# sessions when there is no batch file, and selects within one when there is
if sessions and LIST_FILE.match(sessions):
    ...

# finally, narrow by the session specification and the filter
slist = select_sessions(records, sessions=sessions, filter=filter,
                        sessionsfolder=sessionsfolder)
```

## Matching is glob matching

Session ids and filter values are matched as globs — `*`, `?`, `[abc]` —
through `fnmatch.fnmatchcase`, everywhere and for every entry point.
`--sessions=S1*` selects `S10` and `S11`; `--sessions=S1` selects `S1` and
nothing else.

A session specification is split on commas or spaces, so `--sessions='S01,S02'`
and `--sessions='S01 S02'` are the same request. A pipe still splits one too, for
backwards compatibility only: nothing documents or writes it.

## Filters

`--filter` takes `<key>:<value>` pairs against the arbitrary key-value
information a batch file records for each session:

``` bash
--filter="group:control"                 # one criterion
--filter="group:control|group:patient"   # OR — either one
--filter="group:patient&task:rest"       # AND — both
```

Only one operator may appear in one filter; mixing `|` and `&` raises a
`BatchError`. An empty filter selects everything.

## `resolve_sessions` — the QuNex-facing wrapper

`general/core.resolve_sessions()` is what the rest of QuNex calls. It is a thin
wrapper that adds the three things `batch_io` cannot have:

``` python
try:
    slist, header = bio.resolve(batchfile=batchfile, sessions=sessions,
                                filter=filter, sessionsfolder=sessionsfolder)
except bio.BatchError as e:
    # the QuNex error type, tagged with the command that was being run
    raise ge.CommandFailed(command, "Could not compile the list of sessions "
                           "to process", str(e), "Please check your parameters!")

# when running as a SLURM job array, this task's share of the sessions
if "SLURM_ARRAY_TASK_ID" in os.environ:
    slurm_array_ix = int(os.environ["SLURM_ARRAY_TASK_ID"])
    slurm_array_size = int(os.environ["SLURM_ARRAY_TASK_MAX"]) + 1
    slist = slist[slurm_array_ix::slurm_array_size]

# and the folders each session names, made absolute against its own folder,
# unless the caller does not know the sessions folder yet (section 6)
if sessionsfolder and resolve_folders:
    gf.resolve_sessions_folders(slist, sessionsfolder)

return slist, header
```

It returns a pair: **the sessions**, and **the parameters the batch file's header
states**. That second half is what the next section is about.

A batch file that is absent or unreadable is always an error.

## The folders a session record names

A session file, and each session's block in a batch file, records the session's
folders relative to the session's own folder:

``` text
session: OP101
subject: OP101
dicom: dicom
raw_data: nii
data: 4dfp
hcp: hcp
```

so a study can be moved, copied or mounted somewhere else without a file in it
being edited. The fields are `gf.SESSION_FOLDER_FIELDS`: `dicom`, `raw_data`,
`data`, `hcp`, `bids`, `hcpls` and `nhp`.

`batch_io` returns them as they are written; it does not know where a session's
folder is. `gf.resolve_sessions_folders(sessions, sessionsfolder)` makes them
absolute, reading each against `<sessionsfolder>/<session id>`, so a session's
folder has to be named after its id — as processing already required.
`resolve_sessions` calls it whenever it is given a sessions folder and not
`resolve_folders=False`, and with `verbose` it then warns about a folder that does
not exist.

An absolute value, which is what every study written before held, is used as it
is, and so is one that starts with `~`. Writing is the mirror image:
`gf.session_relative(path, session_folder)` returns the path relative to the
session folder when it is inside it, and absolute when it is not — the NHP inbox,
for one. Write a literal or that, never an `os.path.abspath`.

---

# 5. The parameter tiers

A parameter's value can be stated in five places. They form a fixed order, each
tier overriding the ones before it:

| # | Tier | Source name in the report | Where it is written |
|---|---|---|---|
| 1 | the defaults | `default` | `process.arglist` |
| 2 | the batch file header | `batch file` | the `--parameter: value` block at the top of the batch file |
| 3 | a recipe | `recipe`, `recipe run` | the recipe YAML, or the call that started it |
| 4 | the command line | `command line` | what the user typed |
| – | derived: a sessions folder no tier names | `studyfolder` | `<studyfolder>/sessions`, from a study folder tiers 2 to 4 name |
| 5 | the session's own entry | `batch file (session)` | the `_key:` / `--key:` lines in one session's batch file block |

Tiers 1 to 4 are merged once per invocation. Tier 5 is applied per session, as
each session is reached, because it differs between them. The derived row is not a
tier: it is the one value the merge works out rather than takes, described below.

## `merge_options` returns three dictionaries

`general/process.merge_options(command, args, header)` performs the merge and
returns `(options, sources, stated)`.

``` python
options = {"command_ran": command}
sources = {"command_ran": "default"}

def take(source, items):
    # each tier writes over the one before it, and records that it did
    for key, value in items:
        options[key] = value
        sources[key] = source

take("default", [(line[0], line[1]) for line in arglist if len(line) >= 3])

if header:
    # the header goes through the same deprecation remapping as a command line
    take("batch file", gcs.check_deprecated_parameters(header, command).items())

# the command line — or the recipe, for a step a recipe started
from_recipe = set(filter(None,
                  os.environ.get(gcs.RECIPE_PARAMETERS, "").split(",")))

for key, value in args.items():
    source = "recipe" if key in from_recipe else "command line"
    ...
```

**`options`** is the merged dictionary, with every value put through the
`arglist` converters. This is what a processing command is handed.

**`sources`** is a parallel dictionary of the same keys, each naming the tier its
value came from. Keeping it beside the values rather than replacing each value
with a `(value, source)` pair means that every existing reader of `options` is
unaffected — `options["overwrite"]` is still a bool, not a tuple.

**`stated`** is what the tiers actually *wrote*, captured after the deprecation
remap, the variable expansion and the derived sessions folder, but **before** the
converters run:

``` python
# a run that names its study and not its sessions folder works on the study's
# `sessions` folder; a sessions folder stated in any tier wins
if sources["sessionsfolder"] == "default" and options.get("studyfolder"):
    options["sessionsfolder"] = gf.sessions_folder(options["studyfolder"])
    sources["sessionsfolder"] = gcs.FROM_STUDYFOLDER

# what the tiers said, before the recode below has its way with it
stated = {key: options[key] for key, source in sources.items()
          if source != "default"}
```

This third dictionary exists because the two audiences want the same value spelled
differently. A processing command is handed the whole `options` dictionary and
documents `overwrite` as a bool. A utility command is called with parameters and
its signature says `overwrite="no"`, its body doing `overwrite.lower() == "yes"`.
Filling the converted `True` into that signature raises an `AttributeError`. So a
command called with parameters is filled from `stated`, and a command handed the
dictionary gets `options`.

## The sessions folder a run works on

`--studyfolder` is the main path parameter, and the sessions folder follows from
it. `merge_options` settles both, once, for every command class:

* **a sessions folder stated in any tier wins** — on the command line, in the
  batch file header or in a recipe;
* **otherwise a stated study folder gives it**, as `<studyfolder>/sessions`, with
  the source `studyfolder` (`gcs.FROM_STUDYFOLDER`) — the sample above;
* **with neither stated it is the current folder**, which is what `arglist`'s
  `os.path.abspath` converter makes of its empty default, and the source stays
  `default`. `gmri` warns about this on a processing run, since the sessions' own
  folders are then read against the current folder as well.

The derivation comes before `stated` is captured, and its source is not
`default`, so the derived folder is in `stated`: `select_parameters` (section 7)
fills it into every command called with parameters that declares
`sessionsfolder`, a Bash script included, just as if it had been typed.

`options["studyfolder"]` is settled after the converters and is always set:
`gf.study_folder` makes the one stated absolute, or takes the folder a stated
sessions folder is in. With neither stated it is the study `gf.find_study` finds
at or above the current folder (the first carrying a `.qunexstudy` or
`.mnapstudy` marker), else the current folder's parent. A derived value keeps
the source `default`, so a study folder nobody named is never filled into a
command as if somebody had — `create_study` takes the folder it creates.

Before any of that, right after the variable expansion and before `stated` is
captured, `_absolute_folders` makes the stated folders absolute with
`bio.run_path`, `~` and variables expanded: the study is taken from the current
folder, and a sessions folder from the study any tier names, else from the
current folder. So a relative sessions folder named with a study is in that
study, whichever tiers the two came from, and `stated` holds the absolute folders
as well. A blank value — `''`, or nothing but spaces, as from a variable that
expanded to nothing — names nothing, and leaves the folder a lower tier names. A folder given as a bare flag is an `Invalid parameter value!`
error.

From here on both are absolute, and a processing command reads them as they are.
It never derives one from the other: the study's other folders come from
`general/folders.py`, as `gf.subjects_folder(options["studyfolder"])` and
`gf.processing_folder(options["studyfolder"])`. Every other class gets them the
same way: `placement.hand_on_folders` replaces the folders the command line
named with the settled ones, so a script, a MATLAB call or a utility is handed
absolute folders, whatever the user typed.

## How a recipe's tier crosses a process boundary

A recipe runs each of its steps as a separate process, and a command line carries
values but never says where they came from. So `run_recipe` names them in the
step's environment:

``` python
# every parameter the recipe put on this step's command line came from the
# recipe, whatever wrote it — the recipe file, its global parameters, or the
# call that started the recipe
with subprocess.Popen(
        command,
        env={**os.environ, gcs.RECIPE_PARAMETERS: ",".join(command_parameters)},
) as process:
    ...
```

`merge_options` reads that variable and tags those names `recipe` instead of
`command line`. The batch file a step is given it reads for itself, so that tier
still names itself.

---

# 6. The order inside `runCommand`

The sequence matters, and one part of it is not obvious: **the batch file and a
recipe file can name a different study**, and the study is what the folder
relative paths are taken from, the logging settings and the log folder are read
from. So the sessions and the merge have to be settled, and the run placed,
before anything is logged; and the run is placed in the folder it was started
in, before it enters its study.

`gmri.runCommand` is a wrapper: it notes the folder it was started in, calls
`_run_command(command, args, start)`, and changes back to that folder however
the call ends, so a caller in the same process — a test, a script that imports
`gmri` — is never left in a study. `_run_command` runs in this order:

``` python
# 1. deprecated command names and deprecated parameters, including the
#    canonical form of --batchfile / --sessions / --filter (section 3)
command = gcs.check_deprecated_commands(command)
args = gcs.check_deprecated_parameters(args, command)

# 2. what the command line names that is read before the study is known,
#    made absolute; for run_recipe the recipe file is read here, once
typed = args
args, recipe, recipe_named, early_study = gpl.anchor(command, args)
placement_notes = []   # the warnings said before the runlog exists, for it
gpl.warn_read_early(typed, early_study, start, placement_notes)

# 3. a first answer for the sessions folder --sessions are matched in; the
#    folders a recipe names fill only what the command line leaves unnamed
folders = gc.deduce_folders({**args, **recipe_named})

qx_command = qx_commands.get(command.strip())

# 4. which sessions, and what the batch file's header states, less what the
#    run unsets from it -- for a processing command, and for any command given
#    --sessions or --batchfile. The sessions' own folders are left as written:
#    the header read here can still move the sessions folder they are relative to
if processing or "sessions" in args or "batchfile" in args:
    if folders["sessionsfolder"] is None:
        folders["sessionsfolder"] = "."
    sessions, batch_header = gc.resolve_sessions(
        batchfile=args.get("batchfile"), sessions=args.get("sessions"),
        filter=args.get("filter"), sessionsfolder=folders["sessionsfolder"],
        command=command, resolve_folders=False)
    batch_header, unset_from_header = gpl.without_unset(batch_header, args, command)

# 5. the tiers merged into one dictionary, both folders absolute, and the
#    sessions folder derived from the study folder when no tier names one
#    (section 5)
options, sources, stated = gp.merge_options(command, args, batch_header)

# 6. the parameters a command declares that it was not given (section 7)
filled, _ = gcs.select_parameters(stated, sources, qx_command)
filled = {key: value for key, value in filled.items() if key not in args}

# 7. the settled folders, for everything that is handed the command line
gpl.hand_on_folders(options, (args, bargs, eargs))

# 8. the threads the command may use
gcs.set_omp_threads(options)

# 9. the sessions' own folders, against the sessions folder the run works on
if sessions:
    gf.resolve_sessions_folders(sessions, options["sessionsfolder"])

# 10. where the run is, the folder it takes its relative paths from, where it
#     logs and how: one call, still in the folder the run was started in
placement = gpl.place_run(command, args, batch_header, timestamp, qx_command,
                          recipe=recipe)

# 11. the warnings, and into the study
moved, workfolder = gpl.work_in_study(command, placement, typed, start,
                                      scheduled="scheduler" in args,
                                      notes=placement_notes)

# 12. one runlog for the whole invocation, shared by every call it makes
gl.set_active(placement.settings)
run = gl.RunContext(command, args, placement.settings, timestamp=timestamp,
                    name=placement.name, logfolder=placement.logfolder,
                    startfolder=start)

# 13. a command that takes a log folder is handed the run's
if not processing and qx_command.has_arg("logfolder"):
    bargs["logfolder"] = filled["logfolder"] = run.logfolder

# 14. the runlog header, the placement warnings, and the parameter report (section 8)
...

# 15. dispatch, by command class (section 9)
```

Step 2 is `general/placement.py`'s `anchor`. It takes the study from the current
folder, and the batch file, a `.list` of sessions and the recipe file from the
study the command line names, else from the folder a sessions folder it names
is in, else from the current folder (`bio.anchor_command_line`). A command that
creates its study (`bio.CREATES_STUDY`) takes all of them from the current
folder, and `--logstatus`, a file the caller reads, is always taken from there.
For `run_recipe` it also reads the recipe file's tier of the parameters that
place a run, once for the run (`recipe.recipe_folders`): when the command line
names no study, the study the recipe names is the one the batch file, a list of
sessions and the sessions of the call are found in; when it names a sessions
folder without a study, that folder is taken from the study the recipe names, as
`merge_options` takes it from a study the batch file header names, before the
sessions of the call are matched in it. `warn_read_early` says when
one of those files, as typed, names something in the start folder and nothing in
the study, before it is read. Its warnings, and those of step 11, go to stderr, as the
runlog does not exist yet, and are collected in `placement_notes`, which step 14
writes into the runlog after its header.

Step 3 follows the remap so that the folders are deduced from the names in use:
a deprecated `--basefolder` or `--subjectsfolder` has become the sessions folder
it always meant. `deduce_folders(args)` returns `basefolder` (the study),
`known`, `sessionsfolder` and `stated`. The sessions folder is the one stated —
a relative one named together with a study taken from that study — else the
`sessions` folder of the stated study folder. So step 3 already turns
`--studyfolder` into a sessions folder, which step 4 needs: with no batch file,
`--sessions` is globbed in it.

Step 4 filters the header before anything reads it, twice around the
deprecated-name remap (`placement.without_unset`; see *Narrowing to what a command
accepts* in [Invocation](Invocation)): the folders and the log folder a header names place
the run, and a parameter the run unsets is not to be taken for that either.

Step 9 is why step 4 left the sessions' folders alone. They are read against
`options["sessionsfolder"]`, which every tier and the study's own `sessions`
folder have had their say on, and which is also the folder a utility run over
sessions is handed each of them from (section 9).

Step 10 reads the tiers — the command line, the recipe file's tier, the batch
file header, in that order — rather than the merged options, for the same reason
`stated` exists: the merged dictionary answers for folders nobody named.
`options["sessionsfolder"]` is the current folder when nobody named one, and
`options["studyfolder"]` the study marked at or above it, else the folder that is
in, so placing the run from them would put every run in a study.
`gf.run_folders` returns a `Placement`: the `name` the run is filed under
(`gf.run_name`), its `studyfolder`, whether it is `known` (named, rather than
found by its marker), its `base` (`gf.path_base`: the known study once it
exists, unless the command creates it; `None` for the current folder), its
`logfolder`, and the logging `settings` resolved for that study. A header or a
recipe file that names a study moves the run here, and with it the log folder
and the settings.

Step 11 enters `placement.base` with `placement.enter`, the one `os.chdir` in
QuNex besides the one `runCommand` returns with; `run_recipe` is not entered, as
each of its steps enters its own study. Before it moves, it warns about a value
the run was given that names something in the start folder and nothing in the
study. A known study that does not exist yet leaves the run where it is, with a
warning, and under `--scheduler` with a second one, saying that each job decides
again. The banner then carries `relative paths are taken from the study folder:
<study>` when the run moved, and `---> Logs: <folder>` when the run is logged.

`set_omp_threads` at step 8 sets `OMP_NUM_THREADS` to `--omp_threads` if the run
states one, and otherwise to the cores this process may run on divided between the
parallel jobs it was asked for, clamped between one and eight. An environment that
already states the variable is left alone, and a dry run (`--test`) sets nothing:
it starts nothing that would read it. `bin/qunex.sh` exports the same value the same
way before it hands over, and skips it for a dry run (`--test`, or `--run` other
than `run`) as well, so the two entry points hand a command the same environment.
`gmri` honours a dry run of a bash or MATLAB command itself, as none of them reads
`--test`: it reports the call it would make, `test, not run: <call>`, records
`test, not run` as its status and starts nothing.

---

# 7. Handing a command its parameters

There are two ways a command receives its parameters, and which one applies
depends on the command class.

**A processing command is handed the merged dictionary.** `gp.run` passes
`options` through, and the command reads `options["hcp_brainsize"]` and the rest
of what it needs. Nothing has to be selected: the command takes the whole thing.

**Every other class is called with parameters.** A Python utility command is
called as `function(sourcefolder=…, overwrite=…)`; a MATLAB or Bash command is
called with `--parameter='value'` on a command line. So the merged dictionary has
to be narrowed to what that command can actually accept.

## `select_parameters` — fill, never override

``` python
def select_parameters(options, sources, qx_command):
    declared = declared_parameters(qx_command)

    accepted, dropped = {}, []
    for key, value in options.items():
        source = sources.get(key, "default")

        if source == "default":
            continue                    # nobody stated it; the command's own
                                        # default is the better answer
        elif key in declared:
            accepted[key] = value       # the command takes this one
        elif key not in extra_parameters and source not in RUN_WIDE_SOURCES:
            dropped.append(key)         # stated for this command, and unusable

    return accepted, dropped
```

Two rules are worth spelling out.

**Only stated values are returned.** A parameter nobody named is left out, so the
command keeps its own default for it. This is what makes the whole scheme safe to
apply to every command: filling in a value the run never mentioned would override
a command's own considered default with `arglist`'s generic one.

**The command line is layered back on top.** In `gmri`, immediately after the
call:

``` python
filled, _ = gcs.select_parameters(stated, sources, qx_command)
# what the user typed reaches the command exactly as the user typed it
filled = {key: value for key, value in filled.items() if key not in args}
bargs = {**bargs, **filled}
```

That second line is what "never override" means in practice. A batch file header
fills a parameter in; a command line always wins.

## What a command declares

`declared_parameters` asks the registry for both halves of a command's interface:

``` python
def declared_parameters(qx_command):
    # the signature arguments, and the options the documentation declares
    return {arg.name for arg in qx_command.args} | \
           {option.name for option in qx_command.options}
```

This distinction matters. For a Python command the signature is the whole story.
For a MATLAB or Bash command there is no Python signature at all — its parameters
are documented ones and live in `qx_command.options`. Asking only about the
signature would answer "declares nothing" for every Bash command in the suite.

## Dropped parameters: when to warn and when to stay quiet

A parameter that a command cannot take is either a mistake or perfectly normal,
and which one it is depends on the tier that stated it:

``` python
# the tiers that state parameters for a run rather than for one command
RUN_WIDE_SOURCES = ("batch file", "batch file (session)", "recipe run")
```

A batch file's header states parameters for every command that will ever be run
against that study, and a recipe's global parameters state them for every step. A
value of theirs that this command cannot take was meant for another command, and
is dropped **without a word**.

A parameter written against the command itself — on its command line, or against
that step in a recipe — that the command cannot take is a mistake, and is
**named**. `run_recipe` prints it:

``` python
for param in dropped:
    warning = ("\nWARNING: %s is not a parameter of %s and was not passed to "
               "it. Please check the recipe!\n" % (param, command_name))
```

`extra_parameters`, the third category, is the list of run-level parameters that
steer how QuNex runs a command rather than what the command does —
`--batchfile`, `--sessions`, `--filter`, `--studyfolder`, `--sessionsfolder`,
`--scheduler`, `--parsessions`, `--logfolder` and their kin. They are never a
command's business unless the command declares one of them itself. So every
command accepts `--studyfolder`: a processing command finds it in `options`, a
Python utility is called with it only if its signature takes it —
`gc._drop_run_parameters` removes it otherwise — and a Bash script is handed it
only if its usage documents it.

---

# 8. The provenance report

Every run prints a table of the parameters the command is about to be run with,
and where each value came from, before the command runs. The same text goes into
the runlog and into the command's comlog.

``` text
---> Parameters for hcp_pre_freesurfer

     parameter        source         value
     ---------------------------------------------------------------
     batchfile        command line   /study/processing/batch.txt
     hcp_brainsize    batch file     170
     hcp_t2           batch file     NONE
     overwrite        default        False
     sessionsfolder   studyfolder    /study/sessions
     studyfolder      command line   /study
```

and, when a session's own entry overrides one of them, a second block inside that
session:

``` text
---> Parameters for hcp_pre_freesurfer on session S02

     parameter       source                 value
     --------------------------------------------------
     hcp_brainsize   batch file (session)   150
```

In the first table `sessionsfolder` names `studyfolder` as its source: the run
named only the study, and the sessions folder was derived from it (section 5).

`gcs.report_parameters(qx_command, options, sources, session=None)` renders it.
The scoping rule is:

* **normally**, the parameters the command *declares* — its signature arguments
  and its documented options;
* **for a command that declares none this run has a value for**, what was
  specified, since a table of several hundred defaults says nothing about a
  command that does not take them;
* **inside a session**, only the keys the per-session tier states, the rest
  having been reported once for the run.

The banner reports the value the command *receives*, which is why it is given
`{**options, **stated}` for every class except processing. A report that says
`overwrite True` above a call echo that says `overwrite="yes"` is worse than no
report.

---

# 9. The four command classes

The registry records a language and a type for each command, and the dispatch
branches on the pair.

| Class | How it is called | Fanned out over sessions by |
|---|---|---|
| Python, `processing*` | handed the merged `options` dictionary | `gp.run`, which owns the per-session tier and the parallel pool |
| Python, `utility` | called with keyword parameters | `gmri`, when the command takes a per-session `sourcefolder`/`folder` |
| MATLAB | `--parameter='value'` on a MATLAB call | not fanned out |
| Bash | `--parameter='value'` on a shell call | `gmri`, once per session |

## Processing commands

`gp.run(qx_command, args, sessions, options, sources, run_context)` receives
everything already settled and is left with the per-session tier and the
execution:

``` python
def session_options(session):
    """The per session tier, applied and -- when there is one -- reported."""
    soptions, ssources = gcs.update_options(session, options, sources)
    if ssources != sources:
        banner = gcs.report_parameters(qx_command, soptions, ssources,
                                       session=session)
        print(banner)
        run_context.write(banner)
    return soptions
```

`update_options` is where the `_key:` and `--key:` lines in a session's own batch
file block are applied, and it is the only implementation of that mapping.

## Python utility commands

A utility command is called with keyword parameters, filled as section 7
describes. Whether it is run once or once per session is decided by whether the
dispatcher has a way to hand it a single session:

``` python
# a command runs over the sessions only when the dispatcher can hand it one:
# it either takes a session's folder, or it forwards the run's parameters on
# (`eargs`) and fans out itself
if not any(qx_command.has_arg(e) for e in ["sourcefolder", "folder", "eargs"]):
    sessions = None
```

Run over sessions, such a command is called once per session, its `sourcefolder`
or `folder` set to `<sessionsfolder>/<session id>` — the merged
`options["sessionsfolder"]`, so the study's own `sessions` folder when the run
named only the study.

Note what this does **not** ask. A `--batchfile` is not a request to run over its
sessions — it is also where the header comes from, and every command can use the
header. So `qunex import_dicom --batchfile=b.txt` picks up `--unzip` and `--gzip`
from the header and runs once.

## MATLAB and Bash commands

Both are called by composing a command line. `general/run_bash.py` shows the
shape:

``` python
declared = gcs.declared_parameters(qx_command)

for key, value in args.items():
    # the run-level parameters steer how qunex runs the command, not what the
    # script does — unless the script declares one of them itself
    if key in gcs.extra_parameters and key not in declared:
        continue
    # and a processing command's comlog parameters are not a script's either
    if key in PROCESSING_LOG_PARAMETERS and key not in declared:
        continue
    if value is True:
        arglist.append("--%s" % (key))          # a valueless flag
    else:
        # in single quotes a value is taken as it is, but for an apostrophe
        arglist.append("--%s='%s'" % (key, str(value).replace("'", "'\\''")))

com = " ".join(["bash", shlex.quote(script)] + arglist)
```

`--studyfolder` and `--sessionsfolder` are among those run-level parameters, so
a script is handed them only if its usage documents them, and one that documents
`--studyfolder` has to parse it. A script that declares `sessionsfolder` is given
the one derived from the study when the run named only the study, but never the
current-folder default, so it falls back to `<studyfolder>/sessions` itself when
it is given no sessions folder. Both arrive absolute, and the script starts in
the study folder when the run knows it (section 6), so it must not `cd` to find
the study, and it makes a relative path absolute before it changes folder or
writes the path into a file, as `run_qc.sh` does for `--outpath`.
`PROCESSING_LOG_PARAMETERS` are `log`, `logtag` and `comlog_folders`: the
comlog options of a processing command, which no script reads and several stop
on.

A Bash script is written for one session, so `gmri` calls it once per session,
passing the id under the name the script actually reads:

``` python
def _bash_sessions(qx_command, sessions, args):
    # a run that works *across* sessions gets the whole list in one call
    if not sessions or args.get("runtype") in ["group", "list"]:
        return [None]

    # a script that names no session is called once
    if not (gcs.declared_parameters(qx_command) & {"session", "sessions"}):
        return [None]

    return [session["id"] for session in sessions]
```

``` python
def session_parameter(qx_command):
    """
    The name under which a bash script is handed a single session: `session`
    when it declares that, `sessions` otherwise.
    """
    return "session" if "session" in gcs.declared_parameters(qx_command) \
                     else "sessions"
```

Each call gets its own comlog, named
`<command>[_<calculation>|_<modality>]_<session>_<timestamp>`, and the exit code
decides the outcome: a script that exits non-zero fails the run.

---

# 10. The routes a command arrives by

The same command can be reached six ways, and all of them converge on
`gmri.runCommand`.

| Route | What happens |
|---|---|
| `qunex <cmd>` | the shell front end forwards to `gmri` |
| `gmri <cmd>` | straight in |
| a scheduler job | `gs.run_through_scheduler` writes `gmri <cmd> … --sessions="<chunk>"` into a job script, one job per chunk of sessions |
| a recipe step | `run_recipe` starts `gmri <cmd> …` as a subprocess, naming its own parameters in `QX_RECIPE_PARAMETERS` |
| `qunex_container` | writes a job script that runs `qunex <cmd>` inside the container — then the first row |
| XNAT | the container service runs `qunex run_recipe`, and its steps are the fourth row |

## Through a scheduler

`run_through_scheduler` chunks the sessions by `--parsessions` and writes one job
per chunk, re-emitting the canonical parameters:

``` python
# set the sessions this job runs; the later value wins over the earlier one
c_str = c_base + ' --sessions="%s"' % sessionids_array[i]
```

Under a SLURM job array the split happens the other way round — every job is given
the whole list and `resolve_sessions` takes this task's share of it, using
`SLURM_ARRAY_TASK_ID` (section 4).

Every job is handed the run's log folder, exactly once:

``` python
# a job logs in the run's folder rather than deciding one of its own; the
# folder already answers for a --logfolder the run was given, relative or legacy
if run:
    nopt = [(k, v) for k, v in nopt if k != "logfolder"]
    nopt.append(("logfolder", run.logfolder))
```

so each job's runlog and comlogs sit beside the submission's, and its own output,
both streams, goes to `<run.logfolder>/batchlogs/<scheduler>_<name>[_job<NN>].<timestamp>.log`,
`<name>` being `run.name` (`run_recipe_<recipe>` for a recipe). A job starts in
`run.startfolder`, the folder the run was started from rather than the study it
entered, or in `--scheduler_workdir`: the job script begins with `cd <folder> ||`
on every scheduler, as PBS and GridEngine would start it in the home folder. So
the job runs the command line again from where the user ran it, and decides its
study, and where it takes relative paths from, again; the study, the sessions
folder and the batch file it is handed are already absolute (`hand_on_folders`).
A study the run knows from the batch file header is handed on as well
(`placement.for_jobs`): a job started in `--scheduler_workdir` would otherwise
read a relative one again from there. Not for `run_recipe`, whose command line
overrides what each step states: its job reads the recipe file's study again
where it starts.
A dry run — `--test`, or a `--run` other than `run` — submits nothing and creates
no `batchlogs`: it records `test, not submitted: <job>` with the job's command.

## Through a recipe

A recipe step re-enters at `gmri` rather than at `qunex`: for a command the
dispatcher runs, the shell front end would only ask the dispatcher for its command
list (one Python start of its own), search the MATLAB tree, create a log folder
the dispatcher then does not use, re-quote the arguments and `eval` the same call.
The user-facing spelling is still what the recipe reports, because `qunex
<command>` is what a reader of the log would type.

A recipe names its study once, with `studyfolder` among its global parameters,
and `run_recipe` passes it on to the `gmri` call of every step. Narrowing a step
to what its command declares leaves the run-level parameters in place; a Python
utility that cannot be run over sessions keeps few of them, but `studyfolder` is
one. `gmri` then derives the step's sessions folder from it and hands it to the
command as section 7 describes.

Where a recipe logs is decided once, at the front door. `placement.anchor` reads
the recipe file's tier of the parameters that place a run (`recipe.recipe_folders`,
once for the run), and `place_run` places the run with the tiers `[command line,
recipe file, batch file header]`, whether or not `run_recipe` is given
`--batchfile` or `--sessions`. Called over sessions, every recipe run `gmri`
starts is handed the run's folder and logging settings; called once, it is
handed them as well, and `run_recipe` called on its own — from python, not
through `gmri` — places itself with the same `gf.run_folders` call, from its
call and its recipe file. Every step is handed the run's folder with
`--logfolder` (under `layout: nested`, a numbered folder of its own inside it)
and a status record of its own, `status/<NN>_<step>-<timestamp>.yaml`, stamped
with the recipe run, so the recipes of one call over sessions do not overwrite
each other's. The run-wide `logfolder` and `logstatus` are never inherited by a
step as parameters; only a `logfolder` written against a step sends that step
elsewhere.

A step starts in the folder `run_recipe` was started in — `run_recipe` itself is
never entered — and the step's own `gmri` enters the study the step works in:
the one named on the command line, else the step's own, else the recipe's. An
external step is found and run in the recipe's study, or in the folder
`run_recipe` was started in while that study does not exist yet
(`gf.study_exists`: a study holding nothing but the recipe's own logs does not
count), as before the recipe's `create_study` step.

---

# 11. `qunex_container` and the splice

`bin/qunex_container` runs on the login node, outside the container, in the host
Python. It reads `--batchfile`, `--sessions` and `--filter` to work out **how many
jobs to submit and which sessions go in each**. `--batchfile` is passed on to the
command absolute and `--filter` unchanged; `--sessions` is replaced by each job's
share of the ids it selected, or passed on as given when it selected none:

``` python
# the launcher decides the job sizing from these, and keeps the header, which
# places the run (below)...
slist, header = resolve(batchfile=batchfile,
                        sessions=sessions if batchfile else expand_session_globs(sessions, glob_folder),
                        filter=batchfilter,
                        sessionsfolder=glob_folder if batchfile else None)

# ...and the command inside the container gets each job's share
if batchfile is not None:
    qx_command += f'--batchfile="{batchfile}" '
if i < len(sessionids_array):
    qx_command += f'--sessions="{sessionids_array[i]}" '
elif sessions is not None and not sessionids_array:
    qx_command += f'--sessions="{sessions}" '
if batchfilter is not None:
    qx_command += f'--filter="{batchfilter}" '
```

Before it reads anything, `host_anchor` makes the command line's paths absolute as
`gmri` does (`anchor_command_line`, section 6): the study from the folder the
launcher is run from, and the batch file, a `.list` of sessions and the recipe
file from the study the command line names, else from the folder a sessions
folder it names is in — for `run_recipe` also from the study the recipe names —
else from the launch folder; for `run_recipe` a sessions folder named without a
study is taken from the study the recipe names, as `gmri` takes it. The
deprecated folder names are remapped first.
The anchored values are what the launcher reads and what it hands the command,
so the command in the container is given the study, the sessions folder, the
batch file, a list and the recipe file absolute. Its own options — the image in
`--container`, `--script`, `--bind` (`anchored_binds`, which leaves a bare Docker
volume name alone) and `--cuda_path` — are taken from the launch folder too.
Each job script changes into the launch folder after sourcing the QuNex
environment (`cd <folder> 2>/dev/null ||` a warning naming the folder the command
starts in instead), so the command starts where the user ran the launcher, as it
would outside the container, when the container can see that folder.

`glob_folder` is the sessions folder of those anchored folders —
`sessions_folder(studyfolder, sessionsfolder, default=None)`, under any of its
names, or of the folders the recipe names — as inside the container. With a
batch file the sessions are matched there as before. Without one a plain id is
kept as it is and only a glob (`*`, `?`, `[...]`) is expanded against the folder,
so a session whose folder does not exist yet still gets its job; an `import_*`
command's `--sessions` is never matched, as it names sessions to create or
patterns over the inbox.

The run's log folder is decided on the host, by the rule every run is placed by:

``` python
# the batch file header less what the run unsets from it, as QuNex takes it
patterns = unset_patterns(cargs.get(UNSET_BATCH_HEADER))
header, _ = without_unset(header or {}, patterns)
header, _ = without_unset(_canonical(header), patterns)

return run_folders(
    run_name(command, cargs),        # the script's name for a --script run
    [cargs, recipe, header],         # command line, recipe file, batch file header
    timestamp,
    settings=host_settings,          # the user's and the study's qunex_settings.yaml
    creating=command in CREATES_STUDY,
)
```

`host_placement` reads the YAML files with PyYAML, which the host python may not
have: `_read_yaml` then warns about a file that states something that places a
run, and the run is placed without it. A recipe's `{{$VAR}}` labels are resolved
from the launcher's environment and from what the `export` statements of
`--bash_post` set inside the container, as far as the host can tell
(`batch_io.bash_post_exports`: literal values, `$NAME`, `${NAME}` and a leading
`~`, in statements that surely run in the shell that runs the command); a label
it can not resolve is warned about and does not place the run. `gmri` reads a
scheduled run's `--bash` the same way (`placement.run_environment`), so the two
entry points place one recipe alike. The launcher prints the
folder as `---> Logs: <folder>`, creates its `batchlogs`, and hands the folder to
every job's command with exactly one `--logfolder`. Its own files are in
`batchlogs`: each job's container script,
`qunex_container_command_<timestamp>_<job>.sh`, and with `--scheduler` the script
submitted for each job and the job's output, both streams,
`<scheduler>_<name>[_job<NN>].<timestamp>.sh` and `.log`. A submitted job script
changes into the folder the launcher was run from before it starts the container
(`schedule(..., workdir=invoked_from)`), as `gmri`'s jobs do, so that Apptainer
binds that folder rather than the home folder a PBS or GridEngine job starts in.
Nothing goes to `~/qunex` any more.

Because it cannot import QuNex, it carries copies of `batch_io.py` and
`folders.py` spliced into one generated region of the file:

``` python
# --- BEGIN GENERATED from general/batch_io.py and general/folders.py — do not edit; run `qunex build_qx_container` ---
...
# --- END GENERATED ---
```

`qunex build_qx_container` (`python/qx_container_build.py`) performs the splice,
merging the imports of both modules into the launcher's own import block, and the
result is committed, exactly as `qx_commands.yaml` is.
`python/tests/test_container_drift.py` fails if the copy drifts from the sources
or is edited by hand, if either module imports anything beyond the standard
library, and if a name is defined in two of the modules and the launcher's own
code. `general/placement.py` is not spliced: the launcher never changes folder.

**If you change `batch_io.py` or `folders.py`, run `qunex build_qx_container`
and commit the result.**

The same selection is available as a command of its own. `qunex list_sessions`
(an alias, `get_sessions_for_slurm_array`, keeps its older name working) prints
the comma-separated list of sessions a command would run over, given
`--batchfile`, `--sessions`, `--filter` and `--studyfolder` or
`--sessionsfolder`, through the same `resolve_sessions` every command uses. It is
useful for checking a selection before committing a job to it, and for driving
job arrays from a shell script.

---

# 12. What a command author has to do

Most of this machinery needs nothing from you. A registered command receives its
parameters, its sessions and its banner without asking. Seven things are worth
knowing.

**Declare `batchfile` if the command should see the study's parameters.** A
command that takes `--batchfile` is filled from the batch file's header, and the
header is where a study states things once for every command. Declaring it is
either an argument in the signature or an option in the `.. qx_command:` block —
`declared_parameters` reads both.

**Declare what you accept, and no more.** `select_parameters` narrows the tiers
to `declared_parameters`. A parameter that is neither in the signature nor in the
documentation cannot be filled in, and a documented parameter the command does not
read is a promise it does not keep.

**Say which sessions with the canonical three.** `--batchfile` for the file,
`--sessions` for the ids, `--filter` for the key-value criteria. When you need the
resolved list inside Python, call `gc.resolve_sessions()`; do not read the file
yourself.

**A Bash command names its session parameter, and QuNex uses that name.** Declare
`session` if the script reads `--session`, `sessions` if it reads `--sessions`.
`run_bash.session_parameter` looks the answer up in the registry.

**Take the folders as they are settled.** A processing command reads
`options["studyfolder"]` and `options["sessionsfolder"]` and never derives one
from the other — no `dirname(sessionsfolder)`, no `replace("sessions",
"subjects")`; `gf.subjects_folder` and `gf.processing_folder` give the study's
other folders. A Python utility that takes `sessionsfolder` also takes
`studyfolder=None`, last in its signature so that positional callers keep
working, and resolves the pair with `gf.sessions_folder(studyfolder,
sessionsfolder)`. Its documentation lists `--studyfolder` right before
`--sessionsfolder`. A Bash script that documents `--studyfolder` parses it, and
takes `<studyfolder>/sessions` when it is given no sessions folder.

**Write a session's folders relative to it.** A session file or a batch file says
`hcp: hcp`: write a literal, or `gf.session_relative(path, session_folder)`, never
an `os.path.abspath`. A command that reads a session file itself, rather than
through `resolve_sessions`, resolves the record with
`gf.resolve_session_folders(record, session_folder)`.

**Take a user's relative path from the current folder.** The command runs in its
study when the run knows it (section 6), so a relative path the user gives is
resolved against the current folder and nothing else: never
`os.path.join(studyfolder, <path>)`, never `dirname(sessionsfolder)`. Make a path
absolute before changing folder, writing it into a file (a scene, a symlink, a
queued script) or handing it to a process that starts elsewhere. Do not change
folder yourself: `placement.enter` is the one place that does, and
`tests/test_relative_paths_runs.py` fails on any other `os.chdir`. A Bash script
does not `cd` to find its study either.

If you are adding a new dispatch path, one rule governs the ordering: **the batch
file and a recipe file can name a different study**, so the command line is
anchored before anything is read, the sessions and the merge come before the run
is placed, the sessions' own folders are resolved against the merged sessions
folder, and the run is placed by `place_run` — from the tiers, in the folder it
was started in — before it enters its study and before anything is logged. Go
through `runCommand`, which returns to the folder the run was started in.

---

# 13. Rules of thumb

* **One parser.** `batch_io` reads batch files; `gc.resolve_sessions` is how
  QuNex code calls it. Do not write a second reader, in any language.
* **`batch_io` and `folders` stay leaves.** Standard library only, and neither
  imports the other. Tests enforce it, and the container depends on it.
* **Three parameters, canonical meanings.** `--batchfile` is a path,
  `--sessions` selects by id or glob, `--filter` selects by key and value.
* **The study folder first.** The sessions folder is `<studyfolder>/sessions`
  unless one is named, and a named one always wins. `merge_options` settles both
  into `options`, absolute; a command reads them and derives neither.
* **A run works in its study.** A run that knows its study takes every relative
  path from it, because `gmri` enters it; `placement.enter` is the only
  `chdir`, and `runCommand` changes back.
* **A run is placed once.** `gf.run_folders` decides the study, the folder
  relative paths are taken from and the log folder, for every entry point;
  everything the run starts is handed `--logfolder`.
* **A session's folders are relative to it.** `batch_io` returns them as
  written, `resolve_sessions` and `gf` resolve them against
  `<sessionsfolder>/<session id>`, and `gf.session_relative` writes them.
* **Normalise at the front door.** A legacy spelling is remapped once, in
  `normalize_session_parameters`, not per command.
* **Merge once, above the dispatch.** Every command class starts from the same
  dictionary, and the merge happens before anything is logged.
* **Fill, never override.** A tier fills a parameter in; what is stated above it
  always wins. Only stated values are filled, so a command keeps its own defaults.
* **`options` for a processing command, `stated` for everything else.** The
  converters recode values for the dictionary audience; a signature wants what was
  written.
* **Match with globs.** `*`, `?`, `[abc]` — everywhere, for every entry point.
* **A run says where its values came from.** `report_parameters` writes the table
  before the command runs, to the console and to the logs.
* **Rebuild the container after touching `batch_io.py` or `folders.py`.**
  `qunex build_qx_container`, then commit.
