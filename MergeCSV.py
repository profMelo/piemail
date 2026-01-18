#!/usr/bin/env python3
"""
Author: Jesse Melo

Simple script for merging 2 CSV files or a CSV file and CSV style rows from standard in

The script can be used generically with the plethora of command line options, for merging
any two CSV files based on any common column and deciding which columns to keep from the 
merger. However, it was specifically written to merge two CSV files based on a common 
userID column and the summary at the end is written with this in mind.

This script is really meant to be used in a pipeline between a script that manipulates a 
CSV file and then requires merging with another CSV file before their merged output is sent
to another script like an emailing script.

In the context of this project that would look something like:

chmod +x ./GenerateClassList.py
chmod +x ./MergeCSV.py
chmod +x ./EmailClassList.py

./GenerateClassList.py -r -s userid email name | ./MergeCSV.py passwords.csv -s -d -c -m userid | ./EmailClassList.py -d

"""
import df_utils
import web2pandas
import sys
import argparse
import os

def main():
    parser = argparse.ArgumentParser(
        description="Merge 2 CSV files, one of which can come from stdin in a pipeline"
    )

    parser.add_argument(
        "file1",
        help="First CSV file."
    )

    parser.add_argument(
        "file2",
        nargs="?",
        help="Second CSV file. Can be sent over standard input in a pipeline"
    )

    # -o outputFilename argument
    parser.add_argument(
        "-o", "--output",
        help="Specifies the output file. NOT REQUIRED. If -o option is omitted the output will just "
             "go to standard out and can be used in a pipeline. If -o is used without providing a "
             "filepath/filename then the output file will default to output.csv",
        nargs="?",
        metavar="OutputFileName.csv",
        default=None,
        const="out.csv"
    )
     # --quiet flag
    parser.add_argument(
        "-q", "--quiet",
        action="store_true",
        help="Optional argument to skip printing lines for each row processed and instead only print a summary at the end"
    )
     # --summary flag
    parser.add_argument(
        "-s", "--summary",
        action="store_true",
        help="Optional argument to printing summary at end"
    )
    # --noHeader flag
    parser.add_argument(
        "-n", "--noHeader",
        action="store_true",
        help="Remove the header when formatting output"
    )
     # --dropDuplicateDataColumns flag
    parser.add_argument(
        "-d", "--dropDuplicateDataColumns",
        action="store_true",
        help="Optional argument to drop duplicated data columns when merging the lists regardless of whether the column names match"
    )
     # --keepFileTwoDupes
    parser.add_argument(
        "-k", "--keepFileTwoDupes",
        action="store_true",
        help="Optional argument to specify if file 2 columns that are duplicates will be kept in the merger"
             " instead of file 1 duplicate columns. The default is to keep File 1 duplicate colunns over file 2"
    )

     # --compareColsNormalized
    parser.add_argument(
        "-c", "--compareColsNormalized",
        action="store_true",
        help="Optional argument to specify whether to normalize column names for comparison when deciding to drop"
             " a column if it is a duplicate."
    )
    # --matchColumns
    parser.add_argument(
        "-m", "--matchColumns",
        nargs="+",  # Accepts one or more items
        type=web2pandas.mixed_type_converter,   # list can be mix of strings and integers
        help="A column name or list of index numbers from the " 
             "files for performing the merge. OPTIONAL. If the option is "
             "ommitted then merge will be attempted based on an ID or email column.",
        metavar="File1ColumnName File2ColumnName"
    )

    args = parser.parse_args()

    #Generate outputFilename
    if args.output == None:
        outputFilename = None
    else:
        outputFilename = os.path.splitext(args.output)[0] + ".csv"

    df1 = df_utils.df_csv_to_dataframe(args.file1)
    df2 = df_utils.df_csv_to_dataframe(args.file2)

    matches = df_utils.df_merge_with_unmatched(df1, df2, args.matchColumns, not args.keepFileTwoDupes, args.dropDuplicateDataColumns, args.compareColsNormalized )

    df_utils.df_dataframe_to_csv(matches[0], outputFilename, args.quiet, not args.noHeader, True)

    if not args.summary:
        print("\nSummary:", file=sys.stderr)
        print(f"  Matched userids                     : {len(matches[0])}", file=sys.stderr)

        print(
            f"\n  Userids in FIRST file but NOT in SECOND ({len(matches[1])}):",
            file=sys.stderr
        )
        for uid in matches[1][df_utils.df_get_column_name(matches[1],"id", True)]:
            print(f"    - {uid}", file=sys.stderr)

        print(
            f"\n  Userids in SECOND file but NOT in FIRST ({len(matches[2])}):",
            file=sys.stderr
        )
        for uid in matches[2][df_utils.df_get_column_name(matches[2],"id", True)]:
            print(f"    - {uid}", file=sys.stderr)


if __name__ == "__main__":
    main()
