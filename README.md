# Create Address Labels

This will take a CSV file with addresses and create labels. The labels will be formatted for each country, and will be sized to fit on the label itself. To create a PDF with labels in your address book, you will need to export the addressbook as a CSV file, and run `uv run main.py` (or `./main.py`). [uv](https://docs.astral.sh/uv/) installs the dependencies automatically, so no virtual environment or `pip install` is needed. This will generate an output file called `labels.pdf` with all your addresses formatted for Avery 5160 labels. You can print this file and attach the labels to your cards.

![example labels](example.png)

# Input Files

The program uses 4 files as input, and a single file as output:

| filename              | description                                                  |
| --------------------- | ------------------------------------------------------------ |
| countries.json        | list of formattings for countries, this will use the keys from the tsv file to format the label. |
| example.tsv           | file with example addresses, goal is to have one address per country. |
| LabelDimensions.csv   | list of labels, their size and other characteristics of the labels. |
| mappings.json         | mapping from column names to keys used in the application.   |

## Label Dimensions

The `LabelDimensions.csv` file contains specifications for various Avery label types. The dimensions were retrieved from [this GitHub Gist](https://gist.github.com/armadsen/5084458), which provides comprehensive label specifications in a standardized CSV format.

The CSV includes the following columns:
- `labelTypeName` - The brand and model number (e.g., "Avery 5160")
- `labelSheetWidth`, `labelSheetHeight` - Paper dimensions in inches
- `topMargin`, `bottomMargin`, `leftMargin`, `rightMargin` - Page margins
- `numberOfRows`, `numberOfColumns` - Grid layout of labels on the sheet
- `horizontalGutter`, `verticalGutter` - Spacing between labels

The application calculates individual label dimensions automatically based on these specifications.

## Keys used in the code

You will need to map your tsv address book to keys that are used in the application. The `example.tsv` file will show you a simple spreadsheet that can be used with the default `mappings.json`. The following keys are used:

| key        | meaning                                                      |
| ---------- | ------------------------------------------------------------ |
| firstname  | First name of the person                                     |
| lastname   | Last name, of family name, of the person                     |
| fullname   | Fully formatted name, if this is blank it will be created by concattenating first and last name |
| address1   | First address line (such as street)                          |
| address2   | Second address line (such as apartment)                      |
| address3   | Third address line                                           |
| city       | The city of the person                                       |
| state      | The state, or province, or any other larger scope that city. |
| postalcode | The postalcode or zipcode for the address                    |
| country    | The country for the address, this will be used for formatting the address |
| skip       | Optional column, if anything is entered (other than no, false or 0) the address is not printed |

# Application Arguments

The application takes the following arguments (all of them will have defaults)

| argument                                                     | description              | default |
| ------------------------------------------------------------ | ------------------------ | ------- |
| --help<br />-h |show this help message and exit | |
| --labels [LABELS]<br />-l [LABELS] | file with label definitions | LabelDimensions.csv |
| --brand [BRAND]<br />-b [BRAND]                              | brand for address labels | Avery   |
| --number [NUMBER]<br />-n [NUMBER] | label to use for printing | 5160 |
| --padding [PADDING]<br />-p [PADDING] | extra padding inside the label | 4 |
| --font [FONT]<br />-f [FONT] | font to use for label | Times-Roman |
| --drawbox<br />-d |draw a box around the label | false |
| --input [INPUT]<br />-i [INPUT] | tsv or xlsx file with addresses | address.tsv |
| --sheet [SHEET] | sheet to use when the input is an xlsx file | first sheet |
| --mappings [MAPPINGS]<br />-m [MAPPINGS] | file with mappings from tsv to address format | mappings.json |
| --country [COUNTRY]<br/>-c [COUNTRY] |country to not add to label and use for addresses with no country specified | USA |
| --sort<br />-s | sort the labels by last name (if there is no last name column value, the last word of the name is used, ignoring a trailing "Family") | false |
| --output [OUTPUT]<br />-o [OUTPUT] | pdf file that labels are written to | labels.pdf |
