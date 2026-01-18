#!/usr/bin/env python3
"""
Author: Jesse Melo
"""

import web2pandas
import df_utils
import os
import argparse

def main():
    parser = argparse.ArgumentParser(
        description="This python script takes a .xls class list file that was downloaded from "
                    "Fleming Evolve portal and turns it into a CSV file containing the class list."
                    "Additionally, there are options for modifying the classlist. See these options below."
    )

    # inputFilename argument
    parser.add_argument(
        "inputFilename",
        nargs="?",
        default="ps.xls",
        help="Input file name which should end in .xls, if a filename is not provided then ps.xls "
             "will be used by default."
    )

    # -o outputFilename argument
    parser.add_argument(
        "-o", "--output",
        help="Specifies the output file. NOT REQUIRED. If -o option is omitted the output will just "
             "go to standard out and can be used in a pipeline. If -o is used without providing a "
             "filepath/filename then the output file will have the same filepath and name as input "
             "file except the extension will be replaced with .csv",
        nargs="?",
        metavar="OutputFileName.csv",
        default=None,
        const=""
    )

    # --quiet flag
    parser.add_argument(
        "-q", "--quiet",
        action="store_true",
        help="Optional argument to skip printing lines for each row processed and instead only print a summary at the end"
    )

    # --combineFirstAndLastNames option
    parser.add_argument(
        "-c", "--combineFirstAndLastNames",
        type=str,
        nargs="?",
        default=None,
        const="_",
        metavar="\"_\"",
        help="Specifies the character used to combine first and last names (ex: '_' or '.'). "
             "OPTIONAL. If the option is omitted then first and last names will NOT BE COMBINED "
             "and will be stored in seperate columns."
    )

    # --replaceSpacesInNames flag
    parser.add_argument(
        "-r", "--replaceSpacesInNames",
        type=str,
        nargs="?",
        default=None,
        const=".",
        metavar="\".\"",
        help="Specifies the character used to replace spaces in names (ex: '.' or ' '). OPTIONAL. "
             "If the option is omitted then names can contain spaces. Use this option if the list "
             "will be used by another program or script that will not run correctly if it encounters "
             "spaces in the 'Name' or 'First Name' or 'Last Name' columns."
    )

    # --noHeader flag
    parser.add_argument(
        "-n", "--noHeader",
        action="store_true",
        help="Remove the header when formatting output"
    )

    # --selectedColumns
    parser.add_argument(
        "-s", "--selectedColumns",
        nargs="+",  # Accepts one or more items
        type=web2pandas.mixed_type_converter,   # list can be mix of strings and integers
        help="A list of column names, index numbers, or both that you would like " 
             "to select for inclusion in the output. OPTIONAL. If the option is "
             "ommitted then all columns will be selected.",
        metavar="NamedColumn1 3 0 NamedColumn4..."
    )

    args = parser.parse_args()

    #Generate inputFilename
    inputFilename = os.path.splitext(args.inputFilename)[0] + ".xls"

    #Generate outputFilename
    if args.output == None:
        outputFilename = None
    elif args.output == "":
        outputFilename = os.path.splitext(inputFilename)[0] + ".csv"
    else:
        outputFilename = os.path.splitext(args.output)[0] + ".csv"

    try:
        table = web2pandas.html_table_to_dataframe(inputFilename, args.selectedColumns)

        #Replace spaces in names if applicable
        if args.replaceSpacesInNames:
            table = df_utils.df_replace_chars_in_column(table,"Name"," ", args.replaceSpacesInNames)

        #Split the name into two columns
        table = df_utils.df_split_csv_column(table, "name", ["Last Name","First Name"],keepOriginal=False)
        #Combine the name if necessary
        if args.combineFirstAndLastNames:
            table = df_utils.df_combine_columns(table, ["First Name", "Last Name"],"Name", args.combineFirstAndLastNames, False)

        #print to CSV file
        df_utils.df_dataframe_to_csv(table, outputFilename, args.quiet, not args.noHeader)

    except FileNotFoundError:
        print(f"Error: The file '{inputFilename}' was not found.\n\r\n\r")
        parser.print_help()
        print(f"\n\r\n\rError: The file '{inputFilename}' was not found.")
    except Exception as e:
        print(f"An error occurred: {e}\n\r\n\r")
        parser.print_help()

#main calling code
if __name__ == "__main__":
    main()