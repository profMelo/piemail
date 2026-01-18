#!/usr/bin/env python3
"""web2pandas.py
Author: Jesse Melo

An HTML Table file to Pandas Dataframe conversion script

This script supports the transformation of an HTML or MHTML file which
contains a single simple text table into a python standard dataframe. 

The HTML table MUST have a header row specified with <th> tags as this 
will be parsed for the table header, and used to parse the rows. The code
assumes that the table row tags <tr> do not have matching closing tags </tr>
and relies on counting the the number of <td> tags and comparing against the 
number of header <th> tags to determine the end of a row and beginning of next
row. 

The script was designed and tested specifically for Oracle Peoplesoft 
webpages that allow data grids to be downloaded as "an excel file". 
This "excel" file is downloaded as ps.xls and is really just a poorly formatted 
MHTML file that contains a single table with a table header and no row closing
tags </tr>. 

This file can also be imported as a module and contains the following
functions:

    * class FlatTableParser(HTMLParser) - a helper class for parsing the HTML file
    * mixed_type_converter - Normalize a string value by stripping commas and attempting 
                             to convert it to an integer.
    * html_table_to_dataframe - Transforms the html file to a pandas dataframe for processing
    * main - main program takes a few optional arguments then calls the appropriate functions 
             to transform input HTML file to output CSV file

Example installation and usage:
pip3 install pandas
python3 web2pandas.py -h
python3 web2pandas.py ps.xls --quiet --noHeader --output classList.csv --selectedColumns Name 0 4 email

ENVIRONMENT REQUIREMENTS:
This script requires that `pandas` be installed within the Python
environment you are running this script in.

The script also uses python features from python 3.10 (Union type annotation)
for enforcing types. See https://docs.python.org/3/library/stdtypes.html#types-union

Pandas 1.4.0 to 2.2.5 (Maybe higher)
Python 3.10.0 to 3.14.2 (Maybe higher)
Numpy version must be compatible with installed Pandas version. 
See tested environments below

Min versions tested environment
python3.10.0
pandas==1.4.0
numpy==1.23.0 (Max numpy version compatible with pandas 1.4.0)
python-dateutil==2.9.0.post0
pytz==2025.2
six==1.17.0

Max versions tested environment (recommended)
python3.14.2
pandas==2.3.3
numpy==2.4.1
python-dateutil==2.9.0.post0
pytz==2025.2
six==1.17.0
tzdata==2025.3
    
"""
import df_utils
import sys
import os
import argparse
import pandas as pd
from html.parser import HTMLParser

# Define the minimum required version as a tuple: (major, minor)
REQUIRED_PYTHON = (3, 10) 

# Check if the current version is less than the required version
if sys.version_info < REQUIRED_PYTHON:
    sys.stderr.write(f"This program requires Python {REQUIRED_PYTHON[0]}.{REQUIRED_PYTHON[1]} or higher. "
                     f"You are using Python {sys.version_info.major}.{sys.version_info.minor}.\n")
    sys.exit(-2)

class FlatTableParser(HTMLParser):
    """
    A simple HTML parser that extracts table headers and cell data
    from an HTML table.

    Attributes:
        headers (list of str): 
            Stores the table header names extracted from <th> tags.
        cells (list of str): 
            Stores the table cell values extracted from <td> tags.
        in_th (bool): 
            True when the parser is inside a <th> tag.
        in_td (bool): 
            True when the parser is inside a <td> tag.
        buffer (str): 
            Temporary storage for accumulating text inside a table cell.
    """
    def __init__(self):
        super().__init__()
        self.headers = []
        self.cells = []
        self.in_th = False
        self.in_td = False
        self.buffer = ""

    def handle_starttag(self, tag, attrs):
        if tag == "th":
            self.in_th = True
            self.buffer = ""
        elif tag == "td":
            self.in_td = True
            self.buffer = ""

    def handle_data(self, data):
        if self.in_th or self.in_td:
            self.buffer += data

    def handle_endtag(self, tag):
        if tag == "th":
            self.headers.append(self.buffer.strip())
            self.in_th = False
        elif tag == "td":
            self.cells.append(self.buffer.strip())
            self.in_td = False

def mixed_type_converter(value: str) -> str | int: 
    """
    Normalize a string value by stripping commas and attempting to convert it to an integer.

    The function removes leading and trailing commas from the input string. If the
    cleaned value can be converted to an integer, the integer is returned.
    Otherwise, the cleaned string is returned.

    Args:
        value (str): The input string to normalize and convert.

    Returns:
        str | int: The converted integer if successful, otherwise the cleaned string.
    """
    # first strip leading or trailing space or comma
    value = value.strip(',')
    try:
        # Try converting to an integer
        return int(value)
    except ValueError:
        # return stripped string
        return value

    
def html_table_to_dataframe(inputFile: str, selectedColumns: list[str|int] | None = None, convertEmptyToStr: bool = True) -> pd.DataFrame:
    """
    Parse an HTML file representing a table and return its contents as a pandas DataFrame.

    Args:
        inputFile (str): 
            Path to the HTML file containing the table data.
        selectedColumns  (list[str|int] | None, optional ) 
            A selected subset of columns to add to the output. This is a list which can
            be a mixture of column names (str) and/or column indexes (int). If the list is empty
            or the parameter is omitted or None, ALL the columns will be selected. Defaults to None
        convertEmptyToStr (bool, optional)
            Specifies whether empty cells in the table should be converted to an empty string.
            By default in Pandas the dataframe will contain NaN instead of an empty string.

    Returns:
        pandas.DataFrame: 
            A DataFrame containing the table data with headers as column names.
            Returns an empty DataFrame if an error occurs or if the file is not found.

    Raises:
        All errors are caught internally and error printed to standard error then empty dataframe returned
        FileNotFoundError: 
            If the specified input file does not exist 
        ValueError: 
            If no table headers (<th> tags) are found in the HTML file.
        Exception: 
            Any other exceptions encountered during file reading or parsing 
    """
    try:
        # open HTML file for parsing
        with open(inputFile, "r", encoding="utf-8", errors="ignore") as f:
            html = f.read()

        # parse the HTML file
        parser = FlatTableParser()
        parser.feed(html)

        # make sure the header columns were found
        if not parser.headers:
            raise ValueError("No headers found in input file")

        # count number of columns
        column_count = len(parser.headers)

        # the HTML file does not have end tags for rows, so this code parses the data rows
        # based on the number of columns found in the header using list comprehension
        rows = [
            parser.cells[i:i + column_count]
            for i in range(0, len(parser.cells), column_count)
            if len(parser.cells[i:i + column_count]) == column_count
        ]

        # create DataFrame
        df = pd.DataFrame(rows, columns=parser.headers)
        if convertEmptyToStr:
            df.fillna("", inplace=True)


        # if only certain columns are going to be selected, then select them now
        if selectedColumns:
            df = df_utils.df_select_columns(df, selectedColumns)
        
        return df
    
    except FileNotFoundError:
        print(f"\n\rError: The file '{inputFile}' was not found.\n\r",  file=sys.stderr)
    except Exception as e:
        print(f"An error occurred while processing {inputFile}." 
              f"The error was: {e}",  file=sys.stderr)
    #error occured return empty dataframe
    return pd.DataFrame()
    


# main function parses command line and executes a HTML file to CSV file conversion 
def main():

    parser = argparse.ArgumentParser(
        description="This python script takes an HTML file containing a table and turns it into a CSV file"
    )

    # inputFilename argument
    parser.add_argument(
        "inputFilename",
        nargs="?",
        default="ps.xls",
        help="Specifies the input file which should be an HTML file containing a table. If a filepath/filename is not provided then the script will look for ps.xls in the current directory by default."
    )

    # -o outputFilename argument
    parser.add_argument(
        "-o", "--output",
        help="Specifies the output file. NOT REQUIRED. If -o option is omitted the output will just go to standard out and can be used in a pipeline. If -o is used without providing a filepath/filename then the output file will have the same filepath and name as input file except the extension will be replaced with .csv",
        nargs="?",
        metavar="OutputFileName.csv",
        default=None,
        const=""
    )

    # --quiet flag
    parser.add_argument(
        "-q", "--quiet",
        action="store_true",
        help="Quiet operation, an optional flag to skip sending each row processed to standard out."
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
        type=mixed_type_converter,   # list can be mix of strings and integers
        help="A list of column names, index numbers, or both that you would like " 
             "to select for inclusion in the output. OPTIONAL. If the option is "
             "ommitted then all columns will be selected.",
        metavar="NamedColumn1 3 0 NamedColumn4..."
    )

    args = parser.parse_args()

    #check for valid argument combinations
    if (args.output == None) and args.quiet:
        print(f"\n\r\n\rERROR Incorrect usage: -q flag can not be used when -o is absent because then there is no output file and nothing to write to the screen\n\r\n\r")
        parser.print_help()
        sys.exit(-1)

    inputFilename = args.inputFilename

    #Generate outputFilename
    if args.output == None:
        outputFilename = None
    elif args.output == "":
        outputFilename = os.path.splitext(inputFilename)[0] + ".csv"
    else:
        outputFilename = os.path.splitext(args.output)[0] + ".csv"
        

    # call function to transform HTML file into a dataframe
    table = html_table_to_dataframe(inputFilename, args.selectedColumns)
    # call function to export the dataframe to a csv file
    df_utils.df_dataframe_to_csv(table, outputFile=outputFilename, quiet=args.quiet, header=not args.noHeader)

#main calling code
if __name__ == "__main__":
    main()
