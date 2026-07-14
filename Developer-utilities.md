# Developer utilities and classes

[TOC]

QuNex ships a number of reusable classes and helper utilities that developers can build
on when writing new commands, rather than re-implementing the same logic each time. This
page collects them. It is intended to grow as more shared building blocks are documented.

# The `SessionList` class

When QuNex reads the sessions listed in a batch file, it returns them as a `SessionList`
(defined in `python/qx_utilities/general/core.py`). A `SessionList` is a light subclass of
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
