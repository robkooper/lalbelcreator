#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.8"
# dependencies = ["reportlab>=3.6.2", "openpyxl>=3.1"]
# ///

import argparse
import csv
import json
import math
import os
import unicodedata

from reportlab.lib.colors import black
from reportlab.lib.units import toLength
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas


BASE_DIR = os.path.dirname(os.path.abspath(__file__))


# used for countries without a formatter when the home country has none either
DEFAULT_FORMAT = [
    "{address1}",
    "{address2}",
    "{address3}",
    "{postalcode} {city}",
    "{state}",
    "{country}",
]


def split_name(name):
    """
    Split a name in two at the space closest to the middle.

    :param name: name that is too wide for the label.
    :return: list with one or two strings.
    """
    center = len(name) // 2
    spaces = [i for i, c in enumerate(name) if c == " "]
    if not spaces:
        return [name]
    split = min(spaces, key=lambda i: abs(i - center))
    return [name[:split].strip(), name[split + 1 :].strip()]


def fit_size(canvas, font, fontsizes, lines, label, padding):
    """
    Find the largest font size where all lines fit inside the label, both
    horizontally and vertically.

    :return: tuple of the size, and whether the lines really fit.
    """
    max_width = label["size"]["width"] - 2 * padding
    max_height = label["size"]["height"] - 2 * padding
    for size in fontsizes:
        if max_height / len(lines) < size:
            continue
        if all(canvas.stringWidth(line, font, size) <= max_width for line in lines):
            return size, True
    # nothing fits, use the smallest size that the height allows
    return max(1, min(fontsizes[-1], int(max_height // len(lines)))), False


def print_label(canvas, font, fontsizes, padding, data, label, count, drawlabel):
    x = label["margin"]["left"] + count % label["across"] * (
        label["size"]["width"] + label["padding"]["left"]
    )
    y = label["margin"]["top"] + count // label["across"] * (
        label["size"]["height"] + label["padding"]["top"]
    )

    # a long name is split over two lines if that allows a larger font
    size, fits = fit_size(canvas, font, fontsizes, data, label, padding)
    split = split_name(data[0])
    if len(split) > 1:
        lines = split + data[1:]
        split_size, split_fits = fit_size(canvas, font, fontsizes, lines, label, padding)
        if (split_fits, split_size) > (fits, size):
            data, size = lines, split_size

    # center the block of text vertically, the baseline of each line is
    # about 80% of the line height down from the top of the line.
    canvas.setFont(font, size)
    top = (label["size"]["height"] - len(data) * size) / 2
    for i, line in enumerate(data):
        canvas.drawString(
            padding + x,
            label["paper"]["height"] - y - top - i * size - 0.8 * size,
            line,
        )

    if drawlabel:
        canvas.rect(
            x,
            label["paper"]["height"] - y,
            label["size"]["width"],
            -label["size"]["height"],
            fill=0,
        )


def format_address(address, countries, country):
    """
    Format the address based on country. Different countries format
    addresses differently, stay as close as possible to the
    formatting for each country.

    :param address: dictionary with the name and address of the recipient.
    :param countries: how to format the address for a specific country.
    :param country: country to use as default and not add to label
    :return: array of strings with the formatted address, or None if nothing is left.
    """

    # without an address only the name is printed, so it can be filled in by hand
    if not any(
        address[k].strip()
        for k in ("address1", "address2", "address3", "city", "state", "postalcode")
    ):
        print(f"No address for {address['name']}, printing name only.")
        return [address["name"]] if address["name"].strip() else None

    rows = [address["name"]]

    country = country.strip()
    address["country"] = address["country"].strip()
    if address["country"]:
        address_country = address["country"].lower()
    else:
        print(f"Missing country for {address['name']}, assuming {country}.")
        address_country = country.lower()

    homeformatter = None
    for formatter in countries:
        if not homeformatter and country.lower() in formatter["country"]:
            homeformatter = formatter
        if address_country in formatter["country"]:
            if country.lower() in formatter["country"]:
                address["country"] = ""
            for f in formatter["format"]:
                rows.append(f.format(**address))
            break
    else:
        print(f"No formatter found for {address['country']}")
        for f in (homeformatter or {"format": DEFAULT_FORMAT})["format"]:
            rows.append(f.format(**address))

    # remove empty lines
    result = []
    for line in rows:
        line = line.strip().strip(",")
        if line:
            result.append(line)

    # if empty, just return None
    if result:
        return result
    else:
        return None


def get_field(header, row, name, default=""):
    try:
        return row[header.index(name)]
    except ValueError:
        pass
    except IndexError:
        pass
    return default


def is_skipped(header, row):
    """
    Check the skip column. Anything in the column means the address is not
    printed, except for empty and false-like values (no, false, 0), so a
    checkbox column in a spreadsheet works as well.
    """
    value = get_field(header, row, "skip").strip().lower()
    return value not in ("", "no", "n", "false", "0")


def get_name(header, row):
    """
    Given the tsv file, return the name. The name is either display
    name, full name, or concatenation of first and last name.
    :param header: header of the tsv file to find column names.
    :param row: the row with the address information.
    :return: the full name of the person to print.
    """

    name = get_field(header, row, "fullname")

    if not name:
        # combine first and last name
        firstname = get_field(header, row, "firstname")
        lastname = get_field(header, row, "lastname")
        name = " ".join([firstname, lastname])

    return name


US_NAMES = ("", "us", "usa", "united states", "united states of america")


def fix_postalcode(postalcode, country):
    """
    Spreadsheets store zip codes as numbers and drop the leading zero,
    restore it for US addresses (2478 -> 02478).
    """
    postalcode = postalcode.strip()
    if postalcode.isdigit() and len(postalcode) < 5 and country.strip().lower() in US_NAMES:
        postalcode = postalcode.zfill(5)
    return postalcode


def get_address(header, row):
    country = get_field(header, row, "country")
    return {
        "name": get_name(header, row),
        "address1": get_field(header, row, "address1"),
        "address2": get_field(header, row, "address2"),
        "address3": get_field(header, row, "address3"),
        "postalcode": fix_postalcode(get_field(header, row, "postalcode"), country),
        "city": get_field(header, row, "city"),
        "state": get_field(header, row, "state"),
        "country": country,
    }


def read_rows(filename, sheet=None):
    """
    Read the rows from a tsv file, or from a sheet in an xlsx file.

    :param filename: tsv or xlsx file.
    :param sheet: name of the sheet in the xlsx file, default is the first sheet.
    :return: list of rows, each row is a list of strings.
    """
    if not filename.lower().endswith(".xlsx"):
        with open(filename, newline="", encoding="utf-8-sig") as tsvfile:
            return list(csv.reader(tsvfile, delimiter="\t", quotechar='"'))

    from openpyxl import load_workbook

    workbook = load_workbook(filename, read_only=True, data_only=True)
    worksheet = workbook[sheet] if sheet else workbook.worksheets[0]
    rows = []
    for row in worksheet.iter_rows(values_only=True):
        rows.append(
            [
                ""
                if cell is None
                else str(int(cell))
                if isinstance(cell, float) and cell.is_integer()
                else str(cell)
                for cell in row
            ]
        )
    workbook.close()
    return rows


def sort_key(header, row):
    """
    Key to sort addresses by last name, then first name. If the last name
    column is empty it is taken from the end of the name, ignoring a
    trailing "Family".

    :return: tuple with the last name and the rest of the name, lowercase
             and without accents.
    """
    lastname = get_field(header, row, "lastname").strip()
    rest = get_field(header, row, "firstname").strip()
    if not lastname:
        words = get_name(header, row).split()
        if len(words) > 1 and words[-1].lower() in ("family", "fam", "fam."):
            words.pop()
        lastname = words[-1] if words else ""
        rest = " ".join(words[:-1])
    text = unicodedata.normalize("NFKD", f"{lastname}\t{rest}")
    return "".join(c for c in text if not unicodedata.combining(c)).casefold()


def load_label(filename, brand, number):
    label_name = f"{brand} {number}".lower()
    header = None
    with open(filename, newline="", encoding="utf-8-sig") as csvfile:
        reader = csv.reader(csvfile, delimiter=",", quotechar='"')
        for row in reader:
            if header is None:
                header = row
                continue
            if row and row[0].strip().lower() == label_name:
                # Parse dimensions from new format
                sheet_width = toLength(f"{row[1]} in")
                sheet_height = toLength(f"{row[2]} in")
                top_margin = toLength(f"{row[3]} in")
                bottom_margin = toLength(f"{row[4]} in")
                left_margin = toLength(f"{row[5]} in")
                right_margin = toLength(f"{row[6]} in")
                num_rows = int(row[7])
                num_columns = int(row[8])
                horizontal_gutter = toLength(f"{row[9]} in")
                vertical_gutter = toLength(f"{row[10]} in")

                # Calculate label dimensions
                label_width = (
                    sheet_width
                    - left_margin
                    - right_margin
                    - (num_columns - 1) * horizontal_gutter
                ) / num_columns
                label_height = (
                    sheet_height
                    - top_margin
                    - bottom_margin
                    - (num_rows - 1) * vertical_gutter
                ) / num_rows

                return {
                    "across": num_columns,
                    "down": num_rows,
                    "size": {
                        "width": label_width,
                        "height": label_height,
                    },
                    "padding": {
                        "left": horizontal_gutter,
                        "top": vertical_gutter,
                    },
                    "paper": {
                        "width": sheet_width,
                        "height": sheet_height,
                    },
                    "margin": {
                        "left": left_margin,
                        "top": top_margin,
                    },
                }

    raise ValueError(f"Could not find {brand} {number} amongst labels.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--brand",
        "-b",
        type=str,
        nargs="?",
        default="Avery",
        help="brand for address labels (Avery)",
    )
    parser.add_argument(
        "--country",
        "-c",
        type=str,
        nargs="?",
        default="USA",
        help="country to not add to label and use for addresses with no country specified",
    )
    parser.add_argument(
        "--drawbox", "-d", action="store_true", help="draw a box around the label"
    )
    parser.add_argument(
        "--font",
        "-f",
        type=str,
        nargs="?",
        default="Times-Roman",
        help='font to use for label ("Times-Roman")',
    )
    parser.add_argument(
        "--input",
        "-i",
        type=str,
        nargs="?",
        default="address.tsv",
        help="tsv or xlsx file with addresses (address.tsv)",
    )
    parser.add_argument(
        "--labels",
        "-l",
        type=str,
        nargs="?",
        default=os.path.join(BASE_DIR, "LabelDimensions.csv"),
        help="file with label definitions (LabelDimensions.csv in the script folder)",
    )
    parser.add_argument(
        "--mappings",
        "-m",
        type=str,
        nargs="?",
        default=os.path.join(BASE_DIR, "mappings.json"),
        help="file with mappings from tsv to address format (mappings.json in the script folder)",
    )
    parser.add_argument(
        "--number",
        "-n",
        type=str,
        nargs="?",
        default="5162",
        help="label to use for printing (5162)",
    )
    parser.add_argument(
        "--sheet",
        type=str,
        default=None,
        help="sheet to use when the input is an xlsx file (first sheet)",
    )
    parser.add_argument(
        "--sort",
        "-s",
        action="store_true",
        help="sort the labels by last name",
    )
    parser.add_argument(
        "--output",
        "-o",
        type=str,
        nargs="?",
        default="labels.pdf",
        help="pdf file that labels are written to (labels.pdf)",
    )
    parser.add_argument(
        "--padding",
        "-p",
        type=float,
        default=4,
        help="extra padding inside the label (4)",
    )
    args = parser.parse_args()

    # find the label
    label = load_label(args.labels, args.brand, args.number)

    # load country mappings
    with open(os.path.join(BASE_DIR, "countries.json"), encoding="utf-8") as f:
        countries = json.load(f)
    for x in countries:
        x["country"] = [s.lower() for s in x["country"]]

    padding = args.padding
    fontsizes = [16, 14, 12, 10, 8, 6, 4]

    # create the canvas
    canvas = Canvas(
        args.output, pagesize=(label["paper"]["width"], label["paper"]["height"])
    )
    canvas.setFillColor(black)

    # load font, or use default font
    font = args.font
    if font not in canvas.getAvailableFonts():
        for ext in ["ttf", "ttc"]:
            try:
                pdfmetrics.registerFont(TTFont(font, f"{font}.{ext}"))
                break
            except Exception:
                pass
        else:
            print(f"Could not load {font}, falling back to 'Times-Roman'")
            font = "Times-Roman"

    # load mappings
    with open(args.mappings, encoding="utf-8") as f:
        tsv_mappings = json.load(f)

    # load the tsv file
    entries = []
    header = None
    for row in read_rows(args.input, args.sheet):
        if header is None:
            header = []
            for s in row:
                s = s.lower().replace(" ", "")
                header.append(tsv_mappings.get(s, s))
            continue

        if not any(cell.strip() for cell in row):
            continue

        if is_skipped(header, row):
            print(f"Skipping {get_name(header, row)}, skip is set.")
            continue

        entries.append((sort_key(header, row), get_address(header, row)))

    if args.sort:
        entries.sort(key=lambda entry: entry[0])

    # print each label
    count = 0
    total = 0
    for _, address in entries:
        address = format_address(address, countries, args.country)
        if address:
            print_label(
                canvas,
                font,
                fontsizes,
                padding,
                address,
                label,
                count,
                args.drawbox,
            )
            count += 1
            total += 1
        if count >= label["across"] * label["down"]:
            canvas.showPage()
            count = 0

    per_page = label["across"] * label["down"]
    print(f"Total {total} labels, on {math.ceil(total / per_page)} pages.")

    # Save the PDF file
    canvas.save()


if __name__ == "__main__":
    main()
