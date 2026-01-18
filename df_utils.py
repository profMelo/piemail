"""df_utils.py
Author: Jesse Melo
DataFrame Utilities Module
=========================

This module provides a set of utility functions for working with pandas
DataFrames, including:

- CSV input/output:
    - `df_csv_to_dataframe`: Safely read CSV files or stdin into a DataFrame.
    - `df_dataframe_to_csv`: Write a DataFrame to CSV or stdout with optional stripping and quiet mode.

- Column normalization and management:
    - `df_normalize_str`: Normalize strings for consistent comparison or key matching.
    - `df_normalize_cols`: Normalize DataFrame column names.
    - `ColumnNormalizationError`: Exception raised when normalization results in duplicates.
    - `df_get_column_name`, `df_get_column_index`: Resolve column names and indexes using normalization.
    - `df_duplicate_column_indexes`, `df_drop_duplicate_columns`: Detect and remove duplicate columns.
    - `auto_detect_match_columns`: Automatically detect matching columns between two DataFrames.

- DataFrame merging and manipulation:
    - `df_merge_with_unmatched`: Merge two DataFrames while separating matched and unmatched rows.
    - `df_add_column`: Add a new column with constant or computed values.
    - `df_split_csv_column`: Split a single column containing CSV strings into multiple columns.
    - `df_combine_columns`: Combine multiple columns into one with a separator.
    - `df_replace_chars_in_column`: Replace characters in a column.
    - `df_select_columns`: Select a subset of columns by name or index.

- Miscellaneous:
    - Designed for Python 3.10+.
    - Column and string normalization use `df_normalize_str` for consistency.
    - Includes error handling for common CSV and DataFrame issues.

Module Requirements
-------------------
- Python >= 3.10
- pandas
- re
- sys
- contextlib
- typing
- collections

Usage Example
-------------

import pandas as pd
import df_utils

# Read CSV into DataFrame
df = df_utils.df_csv_to_dataframe("contacts.csv")

# Normalize columns and handle duplicates
try:
    df_normalized = df_utils.df_normalize_cols(df, inplace=False, autosuffix=False)
except df_utils.ColumnNormalizationError as e:
    print("Duplicate columns after normalization:", e.duplicate_columns)
    df_normalized = e.normalized_df

# Add a new computed column
df_normalized = df_utils.df_add_column(
    df_normalized,
    column_name="full_name",
    compute_fn=lambda df: df_utils.df_combine_columns(df, ["first_name", "last_name"], "full_name", separator=" ")
)

# Split a CSV-style column into multiple columns
df_normalized = df_utils.df_split_csv_column(
    df_normalized,
    column="emails",
    new_column_names=["personal_email", "work_email"]
)

# Combine columns into one
df_normalized = df_utils.df_combine_columns(
    df_normalized,
    columns=["personal_email", "work_email"],
    new_column_name="all_emails",
    separator=";"
)

# Write processed DataFrame to CSV
df_utils.df_dataframe_to_csv(df_normalized, outputFile="processed_contacts.csv", quiet=False)
"""

import sys
import pandas as pd
import re
from contextlib import nullcontext
from typing import Callable, Any

# Define the minimum required version as a tuple: (major, minor)
REQUIRED_PYTHON = (3, 10) 

# Check if the current version is less than the required version
if sys.version_info < REQUIRED_PYTHON:
    sys.stderr.write(f"This program requires Python {REQUIRED_PYTHON[0]}.{REQUIRED_PYTHON[1]} or higher. "
                     f"You are using Python {sys.version_info.major}.{sys.version_info.minor}.\n")
    sys.exit(-3)

def df_csv_to_dataframe(csv_file: str | None = None, convertEmptyToStr: bool = True) -> pd.DataFrame:
    """
    Read a CSV file into a pandas DataFrame.

    If csv_file is None or an empty string, the function attempts to read
    CSV data from standard input (stdin).

    If any error occurs while reading the file or stdin, or if the input
    data is not valid CSV, the function returns an empty DataFrame.

    Args:
        csv_file (str | None, optional): Path to the CSV file. If None or empty,
            data is read from standard input. Defaults to None.
        convertEmptyToStr (bool, optional)
            Specifies whether empty cells in the table should be converted to an empty string.
            By default in Pandas the dataframe will contain NaN instead of an empty string.

    Returns:
        pd.DataFrame: A DataFrame containing the CSV data, or an empty
            DataFrame if reading fails.
    """
    try:
        # -------------------------------
        # Read from stdin
        # -------------------------------
        if not csv_file:
            # Check if stdin has data
            if sys.stdin.isatty():
                # No piped input
                return pd.DataFrame()

            try:
                df = pd.read_csv(sys.stdin)
                if convertEmptyToStr:
                    df.fillna("", inplace=True)
                return df
            except Exception:
                return pd.DataFrame()

        # -------------------------------
        # Read from file
        # -------------------------------
        try:
            df = pd.read_csv(csv_file)
            if convertEmptyToStr:
                df.fillna("", inplace=True)
            return df
        except FileNotFoundError:
            return pd.DataFrame()
        except pd.errors.EmptyDataError:
            return pd.DataFrame()
        except pd.errors.ParserError:
            return pd.DataFrame()
        except Exception:
            return pd.DataFrame()

    except Exception:
        # Catch-all safety net
        return pd.DataFrame()
    
def df_dataframe_to_csv(table: pd.DataFrame, outputFile: str | None = "table.csv", quiet = False, header = True, strip = True) -> int:
    """
    Write a pandas DataFrame to a CSV file or to standard output.

    Args:
        table (pd.DataFrame): The DataFrame containing the table data to be written.
        outputFile (str | None, optional): Name of the output CSV file.  
            - If a filename is provided, the data is written to that file.  
            - If None or empty, the data is written to stdout.  
            Defaults to "table.csv".
        quiet (bool, optional): Suppress output to stdout. Only valid if writing
            to a file. Defaults to False.
        header (bool, optional): Include the header row in the output. Defaults to True.
        strip (bool, optional): Strip leading/trailing whitespace from string cells.
            Defaults to True.

    Returns:
        int: The total number of rows written, including the header if written,
        or -1 if an invalid combination of parameters is used (e.g., quiet=True
        and outputFile=None).

    Notes:
        - The function returns the number of rows processed, which may include
          the header row if `header=True`.
        - Errors during writing (e.g., file corruption) are caught and printed
          to stderr.
        - If `quiet=True` and writing to stdout, an error is printed and -1 returned.
    """
    total_processed = 0

    # error if quiet is set and also there is no outputfile
    if (not outputFile) and quiet:
        print(f"\n\r\n\rERROR Incorrect usage: quiet can not be true when outputFile is Null "
            f"because then there is no output file and nothing to write to the screen\n\r\n\r",  file=sys.stderr)
        return -1

    #copy the table so the original input is not changed outside this function
    df = table.copy()

    try:
        # Optionally strip whitespace from every cell
        if strip:
            str_cols = df.select_dtypes(include=["object", "string"]).columns
            df[str_cols] = df[str_cols].apply(lambda col: col.str.strip())

        # Decide where to write
        output_ctx = open(outputFile, "w", newline="", encoding="utf-8") if outputFile else nullcontext(sys.stdout)

        with output_ctx as f:
            # Write CSV using pandas
            df.to_csv(
                f,
                index=False,
                header=header
            )

        # Count rows written (excludes header)
        total_processed = len(df)
        # Count the header if it was written
        if header:
            total_processed += 1

        # Output to std out if not in quiet mode and earlier CSV write was to file and not stdout
        if not quiet and outputFile:
            rows_to_print = df if header else df.iloc[1:]
            for _, row in rows_to_print.iterrows():
                print(", ".join(str(v) for v in row.values))

    except Exception as e:
        print(f"An error occurred. The file '{outputFile}' may be corrupt or incomplete.\n\r" 
              f"Total items processed before the error occured is {total_processed}\n\r"
              f"The error was: {e}",  file=sys.stderr)
        
    return total_processed

import re


# ============================================================
# String normalization
# ============================================================

def df_normalize_str(s: str, space_char: str | None = "") -> str:
    """
    Normalize a string for consistent comparison or key matching.

    Steps:
    - Strip leading/trailing whitespace
    - Convert to lowercase
    - Remove non-alphanumeric characters except spaces
    - Optionally replace whitespace with ``space_char``

    Args:
        s: Input string.
        space_char: Replacement for whitespace, or None to preserve spaces.

    Returns:
        Normalized string.
    """
    s = s.strip().lower()
    s = re.sub(r"[^a-z0-9 ]", "", s)

    if space_char is not None:
        s = re.sub(r"\s+", space_char, s)

    return s


# ============================================================
# Column normalization
# ============================================================

class ColumnNormalizationError(ValueError):
    """
    Raised when column normalization results in duplicate names.

    Attributes:
        normalized_df: DataFrame after normalization.
        duplicate_columns: Colliding column names.
    """

    def __init__(self, normalized_df: pd.DataFrame, duplicate_columns: set[str]) -> None:
        super().__init__(
            "Column normalization resulted in duplicate columns: "
            + ", ".join(sorted(duplicate_columns))
        )
        self.normalized_df = normalized_df
        self.duplicate_columns = duplicate_columns


def df_normalize_cols(
    df: pd.DataFrame,
    *,
    inplace: bool = True,
    space_char: str | None = "_",
    autosuffix: bool = False,
    strict: bool = True,
) -> pd.DataFrame:
    """
    Normalize DataFrame column names using ``df_normalize_str``.

    Args:
        df: Input DataFrame.
        inplace: Normalize in place if True, otherwise return a copy.
        space_char: Whitespace replacement.
        autosuffix: Automatically suffix duplicate columns (e.g. col_2).
        strict: Raise error on collisions if autosuffix is False.

    Returns:
        Normalized DataFrame.

    Raises:
        ColumnNormalizationError: If collisions occur and strict is True.
    """
    target_df = df if inplace else df.copy()

    normalized = [
        df_normalize_str(col, space_char=space_char)
        for col in target_df.columns
    ]

    if autosuffix:
        counts: dict[str, int] = defaultdict(int)
        final_names: list[str] = []

        for name in normalized:
            counts[name] += 1
            if counts[name] == 1:
                final_names.append(name)
            else:
                final_names.append(f"{name}_{counts[name]}")
    else:
        final_names = normalized

    target_df.columns = final_names

    if not autosuffix:
        duplicates = {c for c in final_names if final_names.count(c) > 1}
        if duplicates and strict:
            raise ColumnNormalizationError(target_df, duplicates)

    return target_df


def df_get_column_name(
    df: pd.DataFrame,
    column_name: str,
    contains: bool = False
) -> str:
    """
    Return the actual name of a DataFrame column.

    Matching is case-insensitive and ignores non-alphanumeric characters.
    If contains=True, the function checks whether the normalized column name
    contains the normalized search string.

    Args:
        df (pd.DataFrame): The DataFrame to search.
        column_name (str): Column name (or partial name if contains=True).
        contains (bool, optional): If True, performs a substring match.
            Defaults to False.

    Returns:
        str: actual string of the matching column.

    Raises:
        ValueError: If no matching column is found.
    """
    target = df_normalize_str(column_name)

    for col in df.columns:
        col_norm = df_normalize_str(col)
        if contains:
            if target in col_norm:
                return col
        else:
            if col_norm == target:
                return col

    raise ValueError(f"Column '{column_name}' not found in DataFrame.")


def df_get_column_index(
    df: pd.DataFrame,
    column_name: str,
    contains: bool = False
) -> int:
    """
    Return the index of a DataFrame column by name.

    Matching is case-insensitive and ignores non-alphanumeric characters.
    If contains=True, the function checks whether the normalized column name
    contains the normalized search string.

    Args:
        df (pd.DataFrame): The DataFrame to search.
        column_name (str): Column name (or partial name if contains=True).
        contains (bool, optional): If True, performs a substring match.
            Defaults to False.

    Returns:
        int: Index of the matching column.

    Raises:
        ValueError: If no matching column is found.
    """
   

    target = df_normalize_str(column_name)

    for idx, col in enumerate(df.columns):
        col_norm = df_normalize_str(col)
        if contains:
            if target in col_norm:
                return idx
        else:
            if col_norm == target:
                return idx

    raise ValueError(f"Column '{column_name}' not found in DataFrame.")

def auto_detect_match_columns(
    df1: pd.DataFrame,
    df2: pd.DataFrame
) -> tuple[int, int]:
    """
    Attempt to automatically find matching columns between two DataFrames.

    Priority order:
        1. Column containing 'id'
        2. Column containing 'email'

    Args:
        df1 (pd.DataFrame): First DataFrame.
        df2 (pd.DataFrame): Second DataFrame.

    Returns:
        tuple[int, int]: (df1_match_index, df2_match_index)

    Raises:
        ValueError: If no suitable match columns are found.
    """
    for key in ("id", "email"):
        try:
            idx1 = df_get_column_index(df1, key, contains=True)
            idx2 = df_get_column_index(df2, key, contains=True)
            return idx1, idx2
        except ValueError:
            continue

    raise ValueError(
        "Unable to automatically detect a matching column "
        "using 'id' or 'email'."
    )

from collections import defaultdict
import pandas as pd


def df_duplicate_column_indexes(
    df: pd.DataFrame,
    normalize_col_names: bool = True
) -> dict[str, list[int]]:
    """
    Identify duplicate columns by name in a DataFrame.

    Columns that resolve to the same normalized name are considered duplicates.

    Args:
        df (pd.DataFrame): Input DataFrame.
        normalize_col_names (bool, optional): Whether to normalize column names
            using `df_normalize_str` before checking for duplicates. Defaults to True.

    Returns:
        dict[str, list[int]]: A mapping of normalized column names to lists of
        column indexes that share that name. Names with only one index are
        not considered duplicates in further processing.

    Notes:
        - This function **does not return index pairs**, but a mapping of
          names → all indexes sharing that name.
        - Useful for subsequent duplicate removal.
    """
    name_to_indexes: dict[str, list[int]] = defaultdict(list)

    for idx, col_name in enumerate(df.columns):
        # Normalize column name if requested
        if normalize_col_names:
            col_name = df_normalize_str(col_name) 
        # Build index dictionary with column names as keys
        name_to_indexes[col_name].append(idx)

    return name_to_indexes


# -------------------------------------------------------------------
# Duplicate column cleanup
# -------------------------------------------------------------------

def df_drop_duplicate_columns(
    df: pd.DataFrame,
    keep_first: bool = True, # keep the first instance drop all others, if false keep last instance and drop all others
    drop_duplicate_data : bool = True, # drop column based on duplicated data regardless of column namne
    drop_suffix: str | None = None, # if column suffix is present, drop the column   
    compare_col_names_normalized: bool = True # drop any duplicated columns based on same normalized column names

) -> pd.DataFrame:
    """
    Remove duplicate columns from a DataFrame.

    This function identifies and removes duplicate columns based on:
        1. Column names (normalized if `compare_col_names_normalized=True`)
        2. Column data (if `drop_duplicate_data=True`)
        3. Optional column name suffixes (if `drop_suffix` is provided)

    Args:
        df (pd.DataFrame): The input DataFrame.
        keep_first (bool, optional): When dropping duplicates, keep the first
            occurrence if True; otherwise, keep the last. Defaults to True.
        drop_duplicate_data (bool, optional): Drop columns that are exact
            duplicates of others, regardless of name. Defaults to True.
        drop_suffix (str | None, optional): Drop columns whose names end with
            this suffix. Defaults to None.
        compare_col_names_normalized (bool, optional): Drop columns that have
            identical normalized names. Defaults to True.

    Returns:
        pd.DataFrame: A new DataFrame with duplicates removed.

    Notes:
        - Column removal is cumulative: suffix-based → name-based → data-based.
        - Normalization uses `df_normalize_str` for consistent name comparisons.
        - The returned DataFrame is a copy; the original DataFrame is unchanged.
    """
    df_out = df.copy()

    if drop_suffix is not None:
        # add all columns ending with drop_suffix
        filtered_df = df_out.filter(regex=f"{drop_suffix}$")
        indexes_to_drop = {idx for idx, col in enumerate(df_out.columns) if col in filtered_df}
    else:
        indexes_to_drop: set[int] = set()


    # If dropping same name columns based on normalized names
    if compare_col_names_normalized:
        duplicate_cols = df_duplicate_column_indexes(df_out, compare_col_names_normalized)
        
        # Decide which indexes to drop
        for idx_list in duplicate_cols.values():
            if len(idx_list) > 1:
                if keep_first:
                    # Slice the list from the second element (index 1) to the end
                    slice = idx_list[1:]
                else:
                    # Slice the list from the beginning to the second to last element (index -1)
                    slice = idx_list[:-1]
                for i in slice:
                    indexes_to_drop.add(i)

    # Convert indexes to column labels
    cols_to_drop = [df_out.columns[i] for i in sorted(indexes_to_drop)]

    # Drop and return a new DataFrame
    df_out = df_out.drop(columns=cols_to_drop)   


    # lastly drop columns based on entire columns of data being duplicated (regardless of col name)
    if drop_duplicate_data:
        if keep_first:
            duplicates = df_out.T.duplicated()
        else:
            duplicates = df_out.T.duplicated(keep="last")
        df_out = df_out.loc[:, ~duplicates]

    return df_out


# -------------------------------------------------------------------
# Main merge utility
# -------------------------------------------------------------------

def df_merge_with_unmatched(
    df1: pd.DataFrame,
    df2: pd.DataFrame,
    match_column: str | list[int] | None = None,
    keep_first: bool = True,
    drop_duplicate_data: bool = True,
    compare_cols_normalized_names: bool = True
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """
    Merge two DataFrames and return matched and unmatched rows.

    The function returns:
        1. Rows successfully matched between df1 and df2
        2. Rows from df1 with no match in df2
        3. Rows from df2 with no match in df1

    If match_column is invalid or not provided, the function attempts to
    auto-detect a match column using 'id' or 'email'.

    Args:
        df1 (pd.DataFrame): First input DataFrame.
        df2 (pd.DataFrame): Second input DataFrame.
        match_column (str | list[int] | None):
            - str: column name used in both DataFrames
            - list[int]: [df1_match_index, df2_match_index]
            - None/invalid: auto-detection is attempted

    Returns:
        tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
            (matched_df, unmatched_df1, unmatched_df2)
    """

    # -------------------------------
    # Resolve match column indexes
    # -------------------------------
    match_idx_df1 = None
    match_idx_df2 = None
    auto_detect = False

    # String column name
    if isinstance(match_column, str) and match_column.strip():
        try:
            match_idx_df1 = df_get_column_index(df1, match_column)
            match_idx_df2 = df_get_column_index(df2, match_column)
        except ValueError:
            auto_detect = True
    # Explicit index list
    elif (
        isinstance(match_column, list)
        and len(match_column) == 2
        and all(isinstance(i, int) for i in match_column)
    ):
        match_idx_df1, match_idx_df2 = match_column
    # Anything else → auto-detect
    else:
        auto_detect = True

    if auto_detect:
        try:
            match_idx_df1, match_idx_df2 = auto_detect_match_columns(df1, df2)
        except ValueError:
            match_idx_df1 = match_idx_df2 = None

    if match_idx_df1 is not None and match_idx_df2 is not None and \
       match_idx_df1 >= 0 and match_idx_df1 < len(df1.columns) and \
       match_idx_df2 >= 0 and match_idx_df2 < len(df2.columns):
            col_df1 = df1.columns[match_idx_df1]
            col_df2 = df2.columns[match_idx_df2]
    else:
        # just give up, set the columns both to None, the merge should end up with no matches
        col_df1 = col_df2 = None

    # -------------------------------
    # Perform merge
    # -------------------------------
    merge_suffix = " _ "
    merge_suffix_l = ""
    merge_suffix_r = ""
    if keep_first:
        merge_suffix_r = merge_suffix
    else:
        merge_suffix_l = merge_suffix

    merged = df1.merge(
        df2,
        left_on=col_df1,
        right_on=col_df2,
        how="outer",
        indicator=True,
        suffixes=(merge_suffix_l, merge_suffix_r)
    )

    if drop_duplicate_data:
        # -------------------------------
        # Remove duplicate columns
        # -------------------------------
        merged = df_drop_duplicate_columns(
            merged,
            keep_first,
            drop_duplicate_data,
            merge_suffix,
            compare_cols_normalized_names
        )

    # -------------------------------
    # Split results
    # -------------------------------
    matched_df = merged[merged["_merge"] == "both"].drop(columns="_merge")

    unmatched_df1 = (
        merged[merged["_merge"] == "left_only"]
        .drop(columns="_merge")
        .filter(df1.columns, axis=1)
    )

    unmatched_df2 = (
        merged[merged["_merge"] == "right_only"]
        .drop(columns="_merge")
        .filter(df2.columns, axis=1)
    )

    return matched_df, unmatched_df1, unmatched_df2


def df_add_column(
    df: pd.DataFrame,
    column_name: str,
    value: Any = None,
    compute_fn: Callable[[pd.DataFrame], Any] | None = None,
    **kwargs
) -> pd.DataFrame:
    """
    Add a new column to a pandas DataFrame.

    The column values can either be a constant or computed using a function.

    Args:
        df (pd.DataFrame): The DataFrame to which the column will be added.
        column_name (str): The name of the new column.
        value (any, optional): A constant value to fill the column. Default is None.
        compute_fn (callable, optional): A function to compute the column values.
            Should take the DataFrame as input and return a list, Series, or array.
            Additional keyword arguments can be passed via `kwargs`.
        **kwargs: Additional keyword arguments passed to `compute_fn`.

    Returns:
        pd.DataFrame: A new DataFrame with the added column.

    Raises:
        ValueError: If both `value` and `compute_fn` are None.
    """
    df_copy = df.copy()

    if compute_fn is not None:
        df_copy[column_name] = compute_fn(df_copy, **kwargs)
    elif value is not None:
        df_copy[column_name] = value
    else:
        raise ValueError("Either 'value' or 'compute_fn' must be provided to add a column.")

    return df_copy


def df_split_csv_column(
    df: pd.DataFrame,
    column: str | int,
    new_column_names: list[str],
    sep: str = ",",
    keepOriginal: bool = True
) -> pd.DataFrame:
    """
    Split a CSV-style column into multiple new columns.

    Each value in the original column is split using the specified delimiter.

    Args:
        df (pd.DataFrame): Source DataFrame.
        column (str | int): Column to split (name or index).
        new_column_names (list[str]): Names for the resulting columns.
        sep (str, optional): Delimiter used in the CSV column. Defaults to ','.
        keepOriginal (bool, optional): If True, the original column is retained;
            if False, the original column is removed. Defaults to True.

    Returns:
        pd.DataFrame: A new DataFrame with the split columns added.

    Raises:
        ValueError: If the number of resulting split columns does not match
            the length of `new_column_names`.

    Notes:
        - The returned DataFrame is a copy; the original DataFrame is unchanged.
        - Non-string values in the original column are converted to strings
          before splitting.
    """
    df_copy = df.copy()

    # Resolve column index and name
    if isinstance(column, int):
        col_idx = column
        col_name = df_copy.columns[col_idx]
    else:
        col_name = df_get_column_name(df_copy, column)
        col_idx = df_get_column_index(df_copy, column)

    # Split the column into multiple columns
    split_data = df_copy.iloc[:, col_idx].astype(str).str.split(sep, expand=True)

    # Check that the number of split columns matches the new_column_names
    if split_data.shape[1] != len(new_column_names):
        raise ValueError(
            f"The number of new columns ({len(new_column_names)}) "
            f"does not match the number of items in the CSV column ({split_data.shape[1]})."
        )

    # Assign new column names
    split_data.columns = new_column_names

    # Drop the original column
    if not keepOriginal:
        df_copy.drop(columns=[col_name], axis=1, inplace=True)

    # Concatenate the new columns
    df_copy = pd.concat([df_copy, split_data], axis=1)

    return df_copy

def df_combine_columns(
    df: pd.DataFrame,
    columns: list[str | int],
    new_column_name: str,
    separator: str = "",
    keep_original: bool = True
) -> pd.DataFrame:
    """
    Combine values from multiple columns into a single column.

    The function creates a new column by concatenating the string
    representation of values from the specified columns in each row.

    Args:
        df (pd.DataFrame): Source DataFrame.
        columns (list[str | int]): Columns to combine. Each value can be a
            column name or column index.
        new_column_name (str): Name of the new combined column.
        separator (str, optional): String placed between combined values.
            Defaults to an empty string.
        keep_original (bool, optional): Whether to keep the original columns
            after creating the new column. If False, the source columns
            are removed. Defaults to True.

    Returns:
        pd.DataFrame: A new DataFrame with the combined column added.

    Raises:
        ValueError: If any column cannot be resolved.
    """
    df_out = df.copy()

    # -------------------------------
    # Resolve column indexes
    # -------------------------------
    col_indexes: list[int] = []

    for col in columns:
        if isinstance(col, int):
            col_indexes.append(col)
        else:
            col_indexes.append(df_get_column_index(df_out, col))

    # -------------------------------
    # Create combined column
    # -------------------------------
    df_out[new_column_name] = (
        df_out.iloc[:, col_indexes]
        .astype(str)
        .agg(separator.join, axis=1)
    )

    # -------------------------------
    # Optionally drop original columns
    # -------------------------------
    if not keep_original:
        # Drop by column name to avoid index shifting issues
        drop_cols = [df_out.columns[i] for i in col_indexes]
        df_out = df_out.drop(columns=drop_cols)

    return df_out

import pandas as pd


def df_replace_chars_in_column(
    df: pd.DataFrame,
    column: str | int,
    old: str,
    new: str
) -> pd.DataFrame:
    """
    Replace characters in every string value of a DataFrame column.

    The function iterates over the specified column and replaces all
    occurrences of `old` with `new` for values that are strings.
    Non-string values are left unchanged.

    Args:
        df (pd.DataFrame): Source DataFrame.
        column (str | int): Column to modify (name or index).
        old (str): The substring to replace.
        new (str): The replacement string.

    Returns:
        pd.DataFrame: A new DataFrame with the updated column.

    Raises:
        ValueError: If the column cannot be resolved.
    """
    df_out = df.copy()

    # Resolve column name
    if isinstance(column, int):
        col_name = df_out.columns[column]
    else:
        col_idx = df_get_column_index(df_out, column)
        col_name = df_out.columns[col_idx]

    # Replace characters only in string values
    df_out[col_name] = df_out[col_name].apply(
        lambda x: x.replace(old, new) if isinstance(x, str) else x
    )

    return df_out


def df_select_columns(df: pd.DataFrame, columns: list[str|int]) -> pd.DataFrame:
    """
    Return a new DataFrame containing only the selected columns.

    Args:
        df (pandas.DataFrame):
            The source DataFrame.

        columns (list):
            Columns to select. Can be:
            - a list of column names (str)
            - a list of column indexes (int)
            - or a mix of both

    Returns:
        pandas.DataFrame:
            A new DataFrame with only the chosen columns that were found. 
            Dataframe will come back empty if none of the listed columns are found in the dataframe

    Raises:
        TypeError:
            If column input is not a list or tuple or columns in the list are not either strings or numbers
    """

    if not isinstance(columns, (list, tuple)):
        raise TypeError("columns must be a list or tuple")

    selected_cols: list[str] = []

    for col in columns:
        # Column specified by index
        if isinstance(col, int):
            if col >= 0 and col < len(df.columns):
              selected_cols.append(df.columns[col])
        # Column specified by name
        elif isinstance(col, str):
            try: 
                col_idx = df_get_column_index(df, col)
                selected_cols.append(df.columns[col_idx])
            except ValueError:
                continue
        else:
            raise TypeError(
                f"Invalid column specifier: {col} "
                f"(must be str or int)"
            )
    if selected_cols:
        # Return a NEW dataframe (copy)
        return df[selected_cols].copy()
    
    #return empty dataframe
    return pd.DataFrame()