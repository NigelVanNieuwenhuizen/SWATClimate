#!/usr/bin/env python3

# SWATClimate
# Author: Nigel Van Nieuwenhuizen, MSc
# Created: October 2021
# Last Updated: July 2026

# Global imports
import math, random, itertools, operator, statistics, datetime, copy, os, io

# ClimateDataset class
class _ClimateDataset():
    """An object for storing and manipulating SWAT climate data."""

    # ============================================================
    # PRIVATE METHODS AND CLASS ATTRIBUTES
    # ============================================================
    
    def __init__(self, variable):
        self._dtype = variable
        self._metadata = {} # Station ID, latitude, longitude, and elevation (if present)
        self._data = {} # dict of variables keyed by variable names
        self._variables = self._set_variable(variable) #list of variable names
        self._unit = self._set_unit(variable) #unit for writing station data
        self._stats = self._set_stat_dict() # cache for derived statistics
        self._dates = {} #store both julian and iso dates
        self._seasons = { # a dict to hold season definitions
        "Winter": [12, 1, 2],
        "Spring": [3, 4, 5],
        "Summer": [6, 7, 8],
        "Fall":   [9, 10, 11]}
        self._invalid = -99.0
        self._allowed_metadata = { #a dict of allowed metadata for each file type
        "pcp":  ["id", "lat", "lon", "elev"],
        "tmp":  ["id", "lat", "lon", "elev"],
        "wnd":  ["id"],
        "slr":  ["id"],
        "hmd":  ["id"],
        "pet":  ["id"]}
        self._total_funcs = len([f for f in dir(__class__) if not f.startswith('_')])

    def __repr__(self):
        """If the ClimateDataset object is returned, display a message."""
        return f"SWATClimate ClimateDataset Object ({self._dtype})"

    def _set_variable(self,variable):
        """Set the list of variables when creating a new ClimateDataset.
        
        Parameters:
        
        variable (string): the string representing the climate variable the ClimateDataset will hold. Can be specified as "pcp", "tmp", "wnd", "slr", "hmd", or "pet"."""
        if not variable.lower() in ["pcp","tmp","wnd","slr","hmd","pet"]:
            raise ValueError("Unknown variable type. 'variable' must be one of 'pcp', 'tmp', 'wnd', 'slr', 'hmd', or 'pet'.")
        if variable != "tmp":
            return [variable]
        else:
            return ["tmax","tmin"]

    def _set_stat_dict(self):
        """Initialize the statistics cache dictionary."""
        if self._dtype != "tmp":
            return {self._dtype: {}}
        else:
            return {"tmax": {},"tmin":{}}

    def _set_unit(self,variable):
        """Set the variable unit when creating a new ClimateDataset.
        
        Parameters:
        
        variable (string): the string representing the climate variable the ClimateDataset will hold. Can be specified as "pcp", "tmp", "wnd", "slr", "hmd", or "pet"."""
        vars = ['pcp', 'tmp', 'wnd', 'slr', 'hmd', 'pet']
        units = ["mm","°C","m/s","MJ/m²","fraction","mm"]
        return units[vars.index(variable)]

    def _generate_day_range_julian(self,start,end, ignore_leap_days = False):
        """Return a list of daily dates in a Julian format within the specified range, with years starting on January 1 (001).

        Parameters:

        start (string): the starting date in the date range. Must be in a "yyyy-mm-dd" format. Any character may be used to separate date parts.
        
        end (string): the ending date in the date range. This date is inclusive. Must be in a "yyyy-mm-dd" format. A hyphen "-", forward slash "/", or space " " may be used to separate date parts.
        
        ignore_leap_days (Boolean): flag to indicate if leap days will be included."""
        # detect separator by finding the first non-digit character
        sep_start = next((ch for ch in start if not ch.isdigit()), None)
        sep_end = next((ch for ch in end if not ch.isdigit()), None)
        if sep_start is None or sep_end is None or sep_start != sep_end:
            raise ValueError("Start and end dates must use the same separator.")
        if not isinstance(start, str) or not isinstance(end, str):
            raise ValueError("Start and end dates must be strings in 'yyyy-mm-dd' format.")

        d_sep = sep_start
        start_dt = datetime.datetime.strptime(start, f"%Y{d_sep}%m{d_sep}%d")
        end_dt = datetime.datetime.strptime(end, f"%Y{d_sep}%m{d_sep}%d")

        # inclusive range
        date_generated = [start_dt + datetime.timedelta(days=x) for x in range((end_dt - start_dt).days + 1)]

        # optional leap-day removal
        if ignore_leap_days:
            date_generated = [d for d in date_generated if not (d.month == 2 and d.day == 29)]

        # convert to Julian format
        return [f"{d.year}{d.timetuple().tm_yday:03d}" for d in date_generated]

    def _display_recs(self, start, end):
        """Print a range of records with truncated station columns.
        
        Parameters:
        
        start (integer): the index of the first record to display.
        
        end (integer): the index of the last record to display."""
        if start < 0 or end < 0:
            raise ValueError("Record indices must be non-negative.")
        if start > end:
            raise ValueError("start cannot be greater than end.")
        if end >= self.num_records():
            raise ValueError("Record index out of range.")

        iso_dates = self._dates["iso_dates"]
        n_stations = self.num_stations()

        MAX_SHOW = 5

        # Decide which station indices to show
        if n_stations <= 10:
            idxs = list(range(n_stations))
            use_ellipsis = False
        else:
            idxs = list(range(MAX_SHOW)) + list(range(n_stations - MAX_SHOW, n_stations))
            use_ellipsis = True

        # Build station headers (IDs or indices)
        if self._metadata:
            ids = self._metadata["id"]
            station_headers = [ids[i] for i in idxs]
        else:
            station_headers = [str(i) for i in idxs]

        if use_ellipsis:
            # Insert "..." between head and tail
            station_headers.insert(MAX_SHOW, "...")
        
        def _build_table(var_name):
            """Build a table (list of rows) for a single variable."""
            rows = []

            # Header row
            header = ["Date"]
            header.extend(station_headers)
            rows.append(header)

            # Data rows
            for rec in range(start, end + 1):
                row = [iso_dates[rec]]
                values = self._data[var_name][rec]

                # Extract values for selected stations
                vals = [values[i] for i in idxs]
                if use_ellipsis:
                    vals.insert(MAX_SHOW, "...")

                row.extend(str(v) for v in vals)
                rows.append(row)

            # Compute column widths
            col_widths = [max(len(str(rows[r][c])) for r in range(len(rows)))
                        for c in range(len(rows[0]))]

            # Print table
            print(f"\n{var_name}")
            # Header with separator
            header_line = "  ".join(f"{rows[0][c]:<{col_widths[c]}}" for c in range(len(col_widths)))
            print(header_line)
            print("-" * len(header_line))

            # Data
            for r in range(1, len(rows)):
                line = "  ".join(f"{rows[r][c]:<{col_widths[c]}}" for c in range(len(col_widths)))
                print(line)

        if self._dtype != "tmp":
            _build_table(self._variables[0])
        else:
            # Temperature dataset: print tmax and tmin separately
            _build_table("tmax")
            _build_table("tmin")

        print("")

    def _descriptive_stat(self,vals,stat,decimals = 2):
        """Calculate and return the specified descriptive statistic ('stat') of the input list ('vals').

        Parameters:

        vals (list): the list of values the operation will be performed on. The input list will not be altered by the operation.

        stat (string): the specific statistic to return. Possible statistics are "Count", "Unique Values", "First", "Last", "Sum", "Max", "Min", "Range", "Mean", "Median", "Mode", "IQ1", "IQ3", "IQR", "Standard Deviation", "Standard Error", "Variance", "Coefficient of Variation", "Skewness", and "Kurtosis"
        
        decimals (integer): the number of decimal places float values will be rounded to."""
        if not isinstance(vals, list) or not vals:
            raise TypeError("'vals' must be a non-empty list.")
        if not all(isinstance(v, (int, float)) for v in vals):
            raise ValueError("All elements in 'vals' must be numeric.")
        valid_stats = {
            "Count", "Unique Values", "First", "Last", "Sum", "Max", "Min", "Range", "Mean", "Median", "Mode",
            "IQ1", "IQ3", "IQR", "Standard Deviation", "Standard Error", "Variance",
            "Coefficient of Variation", "Skewness", "Kurtosis"
        }
        if not isinstance(stat, str):
            raise TypeError("'stat' must be a string.")
        if stat not in valid_stats:
            raise ValueError(f"Statistic '{stat}' is not recognized.")
        # Basic stats
        if stat == "Count":
            return len(vals)
        if stat == "Unique Values":
            return len(set(vals))
        if stat == "First":
            return vals[0]
        if stat == "Last":
            return vals[-1]
        if stat == "Sum":
            return round(sum(vals), decimals)
        if stat == "Max":
            return round(max(vals), decimals)
        if stat == "Min":
            return round(min(vals), decimals)
        if stat == "Range":
            return round(max(vals) - min(vals), decimals)
        if stat == "Mean":
            return round(sum(vals) / len(vals), decimals)
        if stat == "Median":
            return round(statistics.median(vals), decimals)
        if stat == "Mode":
            try:
                return round(statistics.mode(vals), decimals)
            except:
                return "None"
        # Quartiles and IQR
        lv = len(vals)
        s_v = sorted(vals)
        if stat == "IQ1":
            if lv % 2 == 0:
                return round(statistics.median(s_v[:lv // 2]), decimals)
            else:
                mid = (lv - 1) // 2
                return round(statistics.median(s_v[:mid]), decimals)
        if stat == "IQ3":
            if lv % 2 == 0:
                return round(statistics.median(s_v[lv // 2:]), decimals)
            else:
                mid = (lv - 1) // 2
                return round(statistics.median(s_v[mid + 1:]), decimals)
        if stat == "IQR":
            if lv % 2 == 0:
                q1 = statistics.median(s_v[:lv // 2])
                q3 = statistics.median(s_v[lv // 2:])
            else:
                mid = (lv - 1) // 2
                q1 = statistics.median(s_v[:mid])
                q3 = statistics.median(s_v[mid + 1:])
            return round(q3 - q1, decimals)
        # Higher-order stats
        mean = sum(vals) / lv
        sum_sqr = 0
        sum_cube = 0
        sum_quart = 0
        for v in vals:
            diff = v - mean
            sum_sqr += diff ** 2
            sum_cube += diff ** 3
            sum_quart += diff ** 4
        if stat == "Standard Deviation":
            return round(math.sqrt(sum_sqr / lv), decimals)
        if stat == "Standard Error":
            std_dev = math.sqrt(sum_sqr / lv)
            return round(std_dev / math.sqrt(lv), decimals)
        if stat == "Variance":
            std_dev = math.sqrt(sum_sqr / lv)
            return round(std_dev * std_dev, decimals)
        if stat == "Coefficient of Variation":
            std_dev = math.sqrt(sum_sqr / lv)
            return round(std_dev / mean, decimals)
        if stat == "Skewness":
            variance = sum_sqr / lv
            return round((sum_cube / lv) / (variance ** 1.5), decimals)
        if stat == "Kurtosis":
            std_dev = math.sqrt(sum_sqr / lv)
            return round((sum_quart / lv) / (std_dev ** 4), decimals)

    def _summary_stats(self,vals, decimals=2):
        """Calculate all descriptive statistics of the input list ('vals') and return a dictionary.

        Parameters:

        vals (list): the list of values the operation will be performed on. The input list will not be altered by the operation.

        decimals (integer): the number of decimal places float values will be rounded to."""
        if not isinstance(vals, list) or not vals:
            raise TypeError("'vals' must be a non-empty list.")
        if not all(isinstance(v, (int, float)) for v in vals):
            raise ValueError("All elements in 'vals' must be numeric.")
        lv = len(vals)
        vsum = round(sum(vals), decimals)
        mean = round(vsum / lv, decimals)
        vmax = round(max(vals), decimals)
        vmin = round(min(vals), decimals)
        data_range = round(vmax - vmin, decimals)
        medi = round(statistics.median(vals), decimals)
        try:
            mode = round(statistics.mode(vals), decimals)
        except:
            mode = "None"
        # Higher-order sums
        sum_sqr = 0
        sum_cube = 0
        sum_quart = 0
        unique_vals = []
        for v in vals:
            if v not in unique_vals:
                unique_vals.append(v)
            diff = v - mean
            sum_sqr += diff ** 2
            sum_cube += diff ** 3
            sum_quart += diff ** 4
        # Quartiles and IQR
        s_v = sorted(vals)
        if lv % 2 == 0:
            q1 = statistics.median(s_v[:lv // 2])
            q3 = statistics.median(s_v[lv // 2:])
        else:
            mid = (lv - 1) // 2
            q1 = statistics.median(s_v[:mid])
            q3 = statistics.median(s_v[mid + 1:])
        q1 = round(q1, decimals)
        q3 = round(q3, decimals)
        iqr = round(q3 - q1, decimals)
        # Standard deviation, variance, etc.
        variance = sum_sqr / lv
        std_dev = round(math.sqrt(variance), decimals)
        std_err = round(std_dev / math.sqrt(lv), decimals)
        var = round(variance, decimals)
        cvar = round(std_dev / mean, decimals)
        # Skewness and kurtosis (corrected formulas)
        skew = round((sum_cube / lv) / (variance ** 1.5), decimals)
        kurt = round((sum_quart / lv) / (variance ** 2), decimals)
        return {
            "Count": lv,
            "Unique Values": len(unique_vals),
            "First": vals[0],
            "Last": vals[-1],
            "Sum": vsum,
            "Max": vmax,
            "Min": vmin,
            "Range": data_range,
            "Mean": mean,
            "Median": medi,
            "Mode": mode,
            "IQ1": q1,
            "IQ3": q3,
            "IQR": iqr,
            "Standard Deviation": std_dev,
            "Standard Error": std_err,
            "Variance": var,
            "Coefficient of Variation": cvar,
            "Skewness": skew,
            "Kurtosis": kurt
        }

    def _daily_agg(self,stat,decimals):
        """Aggregate records to pass to the aggregate function.
        
        Parameters:
        
        stat (string): the specific statistic to return. Possible statistics are "Count", "Unique Values", "First", "Last", "Sum", "Max", "Min", "Range", "Mean", "Median", "Mode", "IQ1", "IQ3", "IQR", "Standard Deviation", "Standard Error", "Variance", "Coefficient of Variation", "Skewness", and "Kurtosis"
        
        decimals (integer): the number of decimal places float values will be rounded to."""
        if self._dtype != "tmp":
            output = []
            for rec in self._data[self._variables[0]]:
                cleaned = [i for i in rec if i != self._invalid]
                if cleaned:
                    val = self._descriptive_stat(cleaned,stat,decimals)
                else:
                    val = self._invalid
                output.append(val)
            return output
        else:
            output = []
            for var in self._variables:
                variable_output = []
                for rec in self._data[var]:
                    cleaned = [i for i in rec if i != self._invalid]
                    if cleaned:
                        val = self._descriptive_stat(cleaned,stat,decimals)
                    else:
                        val = self._invalid
                    variable_output.append(val)
                output.append(variable_output)
            return output

    def _group_consecutive_duplicates_ordered(self,vals):
        """Group consecutive duplicates in an input list ('vals') and return a new nested list. The order the duplicates appear in the input list is preserved.
        
        Parameters:
        
        vals (list): the list of values the operation will be performed on. The input list will not be altered by the operation."""
        if not isinstance(vals, list):
            raise ValueError("'vals' must be a list.")
        if not vals:
            raise ValueError("'vals' must be a non-empty list.")
        return [list(j) for _, j in itertools.groupby(vals)]

    def _group_by_sublist_len(self,vals,nested):
        """Group values in an input one-dimensional list ('vals') into a nested list whose sublists match the lengths of sublists in an input nested list ('nested') and return a new nested list.
        
        Parameters:
        
        vals (list): the list of values the operation will be performed on. The input list will not be altered by the operation.
        
        nested (list): the nested list to match the output sublist length to. Total number of values in all sublists must be equal to the length of the input list."""
        ln = self._len_sublists(nested)  # lengths of each sublist
        output = []
        pos = 0
        for length in ln:
            output.append(vals[pos:pos+length])
            pos += length
        return output

    def _len_sublists(self,vals):
        """Calculate the length of each sub-list in the input nested list ('vals') and return a new list of lengths.
        
        Parameters:
        
        vals (list):the list of values the operation will be performed on. The input list will not be altered by the operation."""
        if not isinstance(vals, list):
            raise ValueError("'vals' must be a list.")
        if not vals:
            raise ValueError("'vals' must be a non-empty list.")
        if not all(isinstance(v, list) for v in vals):
            raise ValueError("All elements of 'vals' must be lists.")
        return [len(v) for v in vals]
   
    def _group_by_year(self,dates,vals):
        """Group the values from an input list ('vals') using a corresponding list of dates ('dates') into lists of values within each year in the date range and return a nested list of yearly sublists.

        Parameters:

        dates (list): the list of dates used to aggregate the input list of values. List of dates must be in a 'yyyy-mm-dd' format. Any character may be used to separate date parts. List of dates must be the same length as the list of values. It is expected that dates are ordered sequentially.

        vals (list): the list of values the operation will be performed on. The input list will not be altered by the operation."""
        if not isinstance(dates, list) or not isinstance(vals, list):
            raise ValueError("Both 'dates' and 'vals' must be lists.")
        if len(dates) != len(vals):
            raise ValueError("'dates' and 'vals' must be the same length.")
        if not all(isinstance(d, str) for d in dates):
            raise ValueError("All dates must be strings in 'yyyy-mm-dd' format.")

        # Grouping
        year_labels = [d[:4] for d in dates]
        year_groups = self._group_consecutive_duplicates_ordered(year_labels)
        return self._group_by_sublist_len(vals, year_groups)

    def _group_by_month(self,dates,vals):
        """Group the values from an input list ('vals') using a corresponding list of dates ('dates') into lists of values within each month in the date range and return a nested list of monthly sublists.

        Parameters:

        dates (list): the list of dates used to aggregate the input list of values. List of dates must be in a 'yyyy-mm-dd' format. Any character may be used to separate date parts. List of dates must be the same length as the list of values. It is expected that dates are ordered sequentially.

        vals (list): the list of values the operation will be performed on. The input list will not be altered by the operation."""
        if not isinstance(dates, list) or not isinstance(vals, list):
            raise ValueError("Both 'dates' and 'vals' must be lists.")
        if len(dates) != len(vals):
            raise ValueError("'dates' and 'vals' must be the same length.")
        if not all(isinstance(d, str) for d in dates):
            raise ValueError("All dates must be strings in 'yyyy-mm-dd' format.")

        # Grouping
        month_labels = [d[:7] for d in dates]  # yyyy-mm
        month_groups = self._group_consecutive_duplicates_ordered(month_labels)
        return self._group_by_sublist_len(vals, month_groups)

    def _group_by_season(self,dates,vals,months):
        """Group the values from an input list ('vals') using a corresponding list of dates ('dates') into lists of values within the specified season ('months') in the date range and return a nested list of season sublists.

        Parameters:

        dates (list): the list of dates used to aggregate the input list of values. List of dates must be in a 'yyyy-mm-dd' format. Any character may be used to separate date parts. List of dates must be the same length as the list of values. It is expected that dates are ordered sequentially.

        vals (list): the list of values the operation will be performed on. The input list will not be altered by the operation.
        
        months (list): a list of integers corresponding to the months within a particular season. For example, if grouping by the winter season, [1,2,12] would correspond to the months of January, February, and December, respectively. Month values should be given in ascending order."""
        if not isinstance(dates, list) or not isinstance(vals, list):
            raise ValueError("Both 'dates' and 'vals' must be lists.")
        if len(dates) != len(vals):
            raise ValueError("'dates' and 'vals' must be the same length.")
        if not all(isinstance(d, str) for d in dates):
            raise ValueError("All dates must be strings in 'yyyy-mm-dd' format.")
        if not isinstance(months, list) or not all(isinstance(m, int) for m in months):
            raise ValueError("'months' must be a list of integers.")

        # Filter by season months (single pass)
        season_dates, season_vals = [], []
        for d, v in zip(dates, vals):
            if int(d[5:7]) in months:
                season_dates.append(d)
                season_vals.append(v)

        # Group by year within the season
        return self._group_by_year(season_dates, season_vals)

    def _aggregate_year(self,dates,vals,method, decimals = 2):
        """Aggregate the values of an input list ('vals') by year using a corresponding list of dates ('dates') and return a new list.

        Parameters:

        dates (list): the list of dates used to aggregate the input list of values. List of dates must be in a 'yyyy-mm-dd' format. Any character may be used to separate date parts. List of dates must be the same length as the list of values. It is expected that dates are ordered sequentially.

        vals (list): the list of values the operation will be performed on. The input list will not be altered by the operation.
        
        method (string): the method used to aggregate the data. Possible aggregation methods are "Count", "Unique Values", "First", "Last", "Sum", "Max", "Min", "Range", "Mean", "Median", "Mode", "IQ1", "IQ3", "IQR", "Standard Deviation", "Standard Error", "Variance", "Skewness", and "Kurtosis" 
        
        decimals (integer): the number of decimal places float values will be rounded to."""
        # Validate inputs
        if not isinstance(dates, list) or not isinstance(vals, list):
            raise ValueError("Both 'dates' and 'vals' must be lists.")
        if len(dates) != len(vals):
            raise ValueError("'dates' and 'vals' must be the same length.")
        if not all(isinstance(d, str) for d in dates):
            raise ValueError("All dates must be strings in 'yyyy-mm-dd' format.")
        if not isinstance(method, str):
            raise ValueError("'method' must be a string.")
        valid_stats = {
        "Count", "Unique Values", "First", "Last", "Sum", "Max", "Min", "Range", "Mean",
        "Median", "Mode", "IQ1", "IQ3", "IQR", "Standard Deviation",
        "Standard Error", "Variance", "Coefficient of Variation",
        "Skewness", "Kurtosis"}

        if method not in valid_stats:
            raise ValueError(f"Unknown statistic '{method}'.")
        v = self._group_by_year(dates, vals)
        output = []
        for d in v:
            cleaned = [i for i in d if i != self._invalid]
            if cleaned:
                output.append(self._descriptive_stat(d, method, decimals))
            else:
                output.append(self._invalid)
        return output

    def _aggregate_month(self,dates,vals,method,decimals):
        """Aggregate the values of an input list ('vals') by month using a corresponding list of dates ('dates') and return a new list.

        Parameters:

        dates (list): the list of dates used to aggregate the input list of values. List of dates must be in a 'yyyy-mm-dd' format. Any character may be used to separate date parts. List of dates must be the same length as the list of values. It is expected that dates are ordered sequentially.

        vals (list): the list of values the operation will be performed on. The input list will not be altered by the operation.
        
        method (string): the method used to aggregate the data. Possible aggregation methods are "Count", "Unique Values", "First", "Last", "Sum", "Max", "Min", "Range", "Mean", "Median", "Mode", "IQ1", "IQ3", "IQR", "Standard Deviation", "Standard Error", "Variance", "Skewness", and "Kurtosis"
        
        decimals (integer): the number of decimal places float values will be rounded to."""
        if not isinstance(dates, list) or not isinstance(vals, list):
            raise ValueError("Both 'dates' and 'vals' must be lists.")
        if len(dates) != len(vals):
            raise ValueError("'dates' and 'vals' must be the same length.")
        if not all(isinstance(d, str) for d in dates):
            raise ValueError("All dates must be strings in 'yyyy-mm-dd' format.")
        if not isinstance(method, str):
            raise ValueError("'method' must be a string.")

        valid_stats = {
        "Count", "Unique Values", "First", "Last","Sum", "Max", "Min", "Range", "Mean",
        "Median", "Mode", "IQ1", "IQ3", "IQR", "Standard Deviation",
        "Standard Error", "Variance", "Coefficient of Variation",
        "Skewness", "Kurtosis"}

        if method not in valid_stats:
            raise ValueError(f"Unknown statistic '{method}'.")
        v = self._group_by_month(dates,vals)
        output = []
        for d in v:
            cleaned = [i for i in d if i != self._invalid]
            if cleaned:
                output.append(self._descriptive_stat(d, method, decimals))
            else:
                output.append(self._invalid)
        return output

    def _aggregate_season(self,dates,vals,months,method,decimals):
        """Aggregate the values of an input list ('vals') by a specified season ('months') using a corresponding list of dates ('dates') and return a new list.

        Parameters:

        dates (list): the list of dates used to aggregate the input list of values. List of dates must be in a 'yyyy-mm-dd' format. Any character may be used to separate date parts. List of dates must be the same length as the list of values. It is expected that dates are ordered sequentially.

        vals (list): the list of values the operation will be performed on. The input list will not be altered by the operation.
        
        months (list): a list of integers corresponding to the months within a particular season. For example, if aggregating within the winter season, [1,2,12] would correspond to the months of January, February, and December, respectively. Month values should be given in ascending order.
        
        method (string): the method used to aggregate the data. Possible aggregation methods are "Count", "Unique Values", "First", "Last", "Sum", "Max", "Min", "Range", "Mean", "Median", "Mode", "IQ1", "IQ3", "IQR", "Standard Deviation", "Standard Error", "Variance", "Skewness", and "Kurtosis" 
        
        decimals (integer): the number of decimal places float values will be rounded to."""
        if not isinstance(dates, list) or not isinstance(vals, list):
            raise ValueError("Both 'dates' and 'vals' must be lists.")
        if len(dates) != len(vals):
            raise ValueError("'dates' and 'vals' must be the same length.")
        if not all(isinstance(d, str) for d in dates):
            raise ValueError("All dates must be strings in 'yyyy-mm-dd' format.")
        if not isinstance(months, list) or not all(isinstance(m, int) for m in months):
            raise ValueError("'months' must be a list of integers.")
        if not isinstance(method, str):
            raise ValueError("'method' must be a string.")

        valid_stats = {
            "Count", "Unique Values", "First", "Last", "Sum", "Max", "Min", "Range", "Mean",
            "Median", "Mode", "IQ1", "IQ3", "IQR", "Standard Deviation",
            "Standard Error", "Variance", "Coefficient of Variation",
            "Skewness", "Kurtosis"
        }

        if method not in valid_stats:
            raise ValueError(f"Unknown statistic '{method}'.")

        # Grouping
        v = self._group_by_season(dates, vals, months)

        # Aggregation
        output = []
        for d in v:
            cleaned = [i for i in d if i != self._invalid]
            if cleaned:
                output.append(self._descriptive_stat(d, method, decimals))
            else:
                output.append(self._invalid)
        return output

    def _compute_categorical_ticks(self,n, num_ticks):
        """Compute the positions of categorical tick labels to sample.
        
        Parameters:
        
        n (integer): the length of the list to sample.
        
        num_ticks (integer): the number of ticks to derive samples for."""
        # Always include first and last
        num_ticks = num_ticks + 1
        positions = [0]

        if num_ticks > 2:
            k = num_ticks - 2
            step = (n - 2) / (k + 1)

            for i in range(1, k + 1):
                pos = int(round(1 + i * step))
                positions.append(pos)

        positions.append(n - 1)
        return positions

    def _normalize_html_filename(self,filename):
        """Ensure the output filename of plots ends with .html.
        
        Parameters:
        
        filename (string): the filename to normalize."""
        directory = os.path.dirname(filename)
        base = os.path.basename(filename)
        root, ext = os.path.splitext(base)

        # Normalize to .html
        if ext.lower() != ".html":
            base = root + ".html"

        return os.path.join(directory, base)

    # ============================================================
    # CORE STRUCTURE AND METADATA
    # ============================================================

    def get_metadata(self, keys = None):
        """Return the selected station metadata as specified by keys. If keys is None, the entire station metadata dictionary is returned. If only one key is specified, a list of the key values will be returned. If multiple keys are specified, a dictionary of key values will be returned.
        
        Parameters:
        
        keys (list, string): a list or string of keys to return."""
        if not self._metadata:
            raise ValueError("ClimateDataset object has no metadata to return.")
        
        # No keys requested, return everything
        if keys is None:
            return self._metadata
        
        if isinstance(keys,str):
            keys = [keys]

        # Validate keys
        missing = [k for k in keys if k not in self._metadata]
        if missing:
            raise KeyError(f"'{missing}' does not exist in station metadata.")
        
        allowed = {"id", "lat", "lon", "elev"}
        invalid = [k for k in keys if k not in allowed]
        if invalid:
            raise KeyError(f"Invalid metadata key(s): {invalid}. Keys must be one of: id, lat, lon, or elev.")

        # One key, return the list directly
        if len(keys) == 1:
            return self._metadata[keys[0]]

        # Multiple keys, return a filtered dict
        return {k: self._metadata[k] for k in keys}

    def set_metadata(self, station_id=None, latitude=None, longitude=None, elevs=None):
        """Set or update station metadata. All metadata lists must be the same length (one entry per station).
        
        Parameters:
        
        station_id (list): the list of string IDs for each station.
        
        latitude (list): the list of float latitudes for each station.

        longitude (list): the list of float longitude for each station.

        elevation (list): the list of integer elevations for each station."""
        allowed = self._allowed_metadata[self._dtype]

        # Collect provided metadata
        provided = {
            "id": station_id,
            "lat": latitude,
            "lon": longitude,
            "elev": elevs,
        }

        # Filter out None values (only update provided keys)
        new_info = {k: v for k, v in provided.items() if v is not None}

        for k in new_info:
            if k not in allowed:
                raise ValueError(f"Metadata field '{k}' is not allowed for '{self._dtype}' data. Allowed fields: {', '.join(allowed)}.")

        if self._metadata:
            # Determine existing length from any field
            existing_len = next(len(v) for v in self._metadata.values())

            # Check each provided list
            for k, v in new_info.items():
                if len(v) != existing_len:
                    raise ValueError(f"Length mismatch for '{k}': expected {existing_len}, got {len(v)}")
        else:
            if new_info:
                # All provided lists must be the same length
                lengths = {len(v) for v in new_info.values()}
                if len(lengths) > 1:
                    raise ValueError(f"All metadata lists must be the same length, got lengths {lengths}")

                provided_len = lengths.pop()

                # If data exists, metadata length must match number of stations
                if self._data:
                    expected = self.num_stations()
                    if provided_len != expected:
                        raise ValueError(f"Metadata length {provided_len} does not match number of stations in data ({expected}).")

                # Initialize metadata dict with only allowed fields
                self._metadata = {f: [] for f in allowed}

        self._metadata.update(new_info)

    def get_dtype(self):
        """Return the data type of the ClimateDataset."""
        return self._dtype

    def get_variables(self):
        """Return the variables of the ClimateDataset."""
        if self._dtype != "tmp":
            return self._variables[0]
        else:
            return self._variables

    def get_unit(self):
        """Return the variable unit of the ClimateDataset."""
        return self._unit

    def get_missing(self):
        """Return the invalid/missing value of the ClimateDataset."""
        return self._invalid

    def is_empty(self):
        """Returns True if this ClimateDataset object has no data and False otherwise."""
        return not self._data

    def clear_data(self):
        """Remove the data, dates, station metadata, and all derived statistics stored in the ClimateDataset object. The data type and variables are not removed."""
        self._metadata = {}
        self._data = {}
        self._stats = {}
        self._dates = {}
        return self
    
    def copy(self):
        """Copy the station metadata, data, dates, and any stored statistics or aggregates of the ClimateDataset and return a new ClimateDataset object."""
        _out = SWATClimate().new_cd(self._dtype)
        _out._metadata = copy.deepcopy(self._metadata)
        _out._dates = copy.deepcopy(self._dates)
        _out._stats = copy.deepcopy(self._stats)
        _out._data = copy.deepcopy(self._data)
        return _out

    def num_records(self):
        """Return the total number of records in the data"""
        if self._data:
            return len(self._data[self._variables[0]])
        else:
            return 0 

    def num_stations(self):
        """Return the total number of stations in the data."""
        if "id" in list(self._metadata.keys()):
            return len(self._metadata["id"])
        elif self._data:
            return len(self._data[self._variables[0]][0])
        else:
            return 0 

    def dimensions(self):
        """Return a tuple of (records, stations), representing the total number of records and stations in the data."""
        return (self.num_records(),self.num_stations())

    # ============================================================
    # DATA ACCESS AND EXTRACTION
    # ============================================================

    def get_data(self):
        """Return all data records in the ClimateDataset object as a nested list, not including dates. Temperature ClimateDatasets will return a tuple of (tmax, tmin)."""
        if self._dtype != "tmp": #for all data other than temperature
            return copy.deepcopy(self._data[self._variables[0]])
        else:
            return [copy.deepcopy(self._data[var]) for var in self._variables]

    def set_data(self,records):
        """Set the ClimateDataset object data to a nested list of rows, not including dates. Temperature ClimateDatasets require a tuple of nested lists in the order of (tmax, tmin).
        
        Parameters: 
        
        records (list, tuple): the nested list of records, or a tuple of nested lists of records."""
        if self._dtype != "tmp": #for all data other than temperature
            if not self.is_empty() and self.num_stations() != len(records[0]):
                raise ValueError("The length of each record in 'records' must be equal to the number of stations.")
            if self._dates["iso_dates"] and not len(self._dates["iso_dates"]) == len(records):
                raise ValueError("The number of records in 'records' must be equal to the length of dates.")
            self._data[self._variables[0]] = copy.deepcopy(records)
        else:
            for i, var in enumerate(self._variables):
                if not self.is_empty() and self.num_stations() != len(records[i]):
                    raise ValueError("The length of each record in 'records' must be equal to the number of stations.")
                if self._dates["iso_dates"] and not len(self._dates["iso_dates"]) == len(records[i]):
                    raise ValueError("The number of records in 'records' must be equal to the length of dates.")
                self._data[var] = copy.deepcopy(records[i])
            return self

    def get_record(self,record):
        """Return the values of a specified record. For Temperature ClimateDatasets, a tuple in the order of (tmax, tmin) will be returned.

        Parameters:

        record (string, integer): the index or date of the record to be returned."""
        if isinstance(record, str) and not self._dates:
            raise ValueError("ClimateDataset has no dates.")
        if isinstance(record, int):
            if record < 0 or record >= self.num_records():
                raise ValueError("Specified index is out of range.")
        
        # convert to integer
        if isinstance(record, str):
            record = self._dates["iso_dates"].index(record)

        if self._dtype != "tmp":
            return self._data[self._variables[0]][record][:]
        else:
            return [self._data[self._variables[0]][record][:], self._data[self._variables[1]][record][:]]

    def get_station(self,station, include_metadata = False):
        """Return the values of a specified station. If metadata is requested, a dictionary will be returned with the variable name as the key for the station's data. Otherwise a list is returned. For temperature ClimateDatasets, a tuple in the order of (tmax, tmin) is returned.

        Parameters:

        column (integer, string): the index or header of the column to be returned.
        
        include_metadata (Boolean): flag to indicate if metadata will be included in the return. If True, the return becomes a dictionary rather than a list."""
        if include_metadata and not self._metadata:
            raise ValueError("ClimateDataset has no station metadata.")
        if isinstance(station, str):
            # Must have metadata to resolve ID
            if not self._metadata:
                raise ValueError("ClimateDataset has no station metadata.")
            if station not in self._metadata["id"]:
                raise ValueError(f"Station ID '{station}' does not exist in ClimateDataset.")
        elif isinstance(station, int):
            if station < 0 or station >= self.num_stations():
                raise ValueError("Station index is out of range.")
        else:
            raise TypeError("Station must be a string ID or an integer index.")
        
        if isinstance(station, str):
            station = self._metadata["id"].index(station)

        # Extract data for this station
        if self._dtype != "tmp":
            var = self._variables[0]
            data = [rec[station] for rec in self._data[var]]
        else:
            # Temperature dataset: preserve order of variables
            data = tuple([ [rec[station] for rec in self._data[var]] for var in self._variables ])

        # Attach metadata if requested and available
        if include_metadata and self._metadata:
            result = {}

            # Add data under variable keys
            if self._dtype != "tmp":
                var = self._variables[0]
                result[var] = data
            else:
                for var, series in zip(self._variables, data):
                    result[var] = series

            # Add metadata fields
            for key, values in self._metadata.items():
                result[key] = values[station]

            return result

        # Otherwise return just the data
        return data
    
    def get_sample(self,num_records):
        """Get a random sample of records ('num_records') and return a new ClimateDataset object. Station metadata will be transferred to the new ClimateDataset, but any cached statistics will not be transferred.
        
        Parameters:
        
        num_records (integer): the number of records in the new ClimateDataset."""
        if num_records > self.num_records():
            num_records = self.num_records()
        if num_records < 0:
            raise ValueError("'num_rows' must be a non-negative integer.")

        _out = SWATClimate().new_cd(self._dtype)
        _out._metadata = copy.deepcopy(self._metadata)

        all_idx = list(range(self.num_records()))
        sample_idx = random.sample(all_idx, num_records)
        sample_idx.sort() # preserve chronological order

        _out._dates = {
            "iso_dates": [self._dates["iso_dates"][i] for i in sample_idx],
            "j_dates":   [self._dates["j_dates"][i]   for i in sample_idx]
        }

        if self._dtype != "tmp":
            varname = self._variables[0]
            _out._data[varname] = [self._data[varname][i][:] for i in sample_idx]
        else:
            # temperature dataset
            for varname in self._variables:
                _out._data[varname] = [self._data[varname][i][:] for i in sample_idx]

        return _out

    # ============================================================
    # DISPLAY AND INSPECTION
    # ============================================================

    def display_object_functions(self):
        """Print a list of all ClimateDataset object functions."""
        print(f"Number of {__class__.__name__[1:]} functions: {len([f for f in dir(__class__) if not f.startswith('__') and not f.startswith('_')])}")
        for f in [f for f in dir(__class__) if not f.startswith("__") and not f.startswith('_')]:
            print(f)

    def head(self, num_recs=5):
        """Print the first records ('num_recs') of the ClimateDataset, with truncation of records. If there are less than 10 stations, all stations will be displayed. If there are more than 10 stations, the first five and last five stations will be displayed.

        Parameters:

        num_recs (integer): the number of first records to be printed."""
        end = min(num_recs - 1, self.num_records() - 1)
        self._display_recs(0, end)
 
    def tail(self, num_recs=5):
        """Print the last records ('num_recs') of the ClimateDataset, with truncation of records. If there are less than 10 stations, all stations will be displayed. If there are more than 10 stations, the first five and last five stations will be displayed.

        Parameters:

        num_recs (integer): the number of last records to be printed."""
        last = self.num_records() - 1
        start = max(0, last - num_recs + 1)
        self._display_recs(start, last)

    def station_overview(self, num_stations=10):
        """Print a table of station metadata.
        
        Parameters:
        
        num_stations (integer): the number of stations to display."""
        if not self._metadata:
            print("This ClimateDataset contains no metadata.")
            return

        fields = list(self._metadata.keys())
        total = self.num_stations()

        # Determine how many stations to show
        n = min(num_stations, total)
        idxs = list(range(n))

        rows = []

        # Header
        header = ["Index"] + fields
        rows.append(header)

        # Data rows
        for i in idxs:
            row = [str(i)]
            for f in fields:
                row.append(str(self._metadata[f][i]))
            rows.append(row)

        col_widths = [
            max(len(rows[r][c]) for r in range(len(rows)))
            for c in range(len(rows[0]))
        ]

        print(f"\nStation Metadata ({n} of {total})")
        print("-" * (sum(col_widths) + 2 * len(col_widths)))

        for r in range(len(rows)):
            line = "  ".join(f"{rows[r][c]:<{col_widths[c]}}" for c in range(len(col_widths)))
            print(line)

        print("")

    def display_stats(self):
        """Print the available cached statistics for each variable in this ClimateDataset."""
        for var in self._variables:
            if not self._stats[var]:
                print(self._stats[var])
                print(f"No stats have been cached for variable '{var}'")
                return
            else:
                print(f"Cached statistics for variable: {var}")
                for key, value in self._stats[var].items():
                    if isinstance(value, dict):
                        print(f"{key}:")
                        for subkey in value.keys():
                            print(f"    {subkey}")
                    else:
                        print(f"{key}")
        print()

    def info(self):
        """Print a summary of the ClimateDataset object, including number of records, date range, number of stations, variables, leap day presence, missing value percentage, station metadata, and memory footprint."""
        import sys

        def _get_size(obj, seen=None):
            """Recursively calculate memory footprint in bytes."""
            size = sys.getsizeof(obj)
            if seen is None:
                seen = set()
            obj_id = id(obj)
            if obj_id in seen:
                return 0
            seen.add(obj_id)

            if isinstance(obj, dict):
                size += sum((_get_size(v, seen) for v in obj.values()))
                size += sum((_get_size(k, seen) for k in obj.keys()))
            elif hasattr(obj, '__dict__'):
                size += _get_size(obj.__dict__, seen)
            elif isinstance(obj, (list, tuple, set, frozenset)):
                size += sum((_get_size(i, seen) for i in obj))
            return size

        vars_str = ", ".join(self._variables)

        if self._metadata:
            meta_fields = ", ".join(self._metadata.keys())
        else:
            meta_fields = "None"

        n_stations = self.num_stations()
        n_records = self.num_records()

        if self._dates:
            iso = self._dates["iso_dates"]
            date_range = f"{iso[0]} - {iso[-1]}"
        else:
            date_range = "None"

        if self._dates:
            leap_present = any(
                (d[5:10] == "02-29") or (d.endswith("02-29"))
                for d in self._dates["iso_dates"]
            )
            leap_str = "present" if leap_present else "absent"
        else:
            leap_str = "absent"

        invalid = self._invalid
        total = n_records * n_stations * len(self._variables)
        if total > 0:
            missing = sum(
                1
                for var in self._variables
                for row in self._data[var]
                for v in row
                if v == invalid
            )
            missing_pct = (missing / total) * 100
        else:
            missing_pct = 0.0

        mem_bytes = _get_size(self._data) + _get_size(self._dates) + _get_size(self._metadata)
        mem_kb = mem_bytes / 1024
        mem_mb = mem_kb / 1024

        # ----------------------------
        # Print summary
        # ----------------------------
        print("\n" + "="*40)
        print("ClimateDataset Info")
        print("="*40)
        print(f"Data Type:       : {self._dtype}")
        print(f"Variables        : {vars_str}")
        print(f"Metadata fields  : {meta_fields}")
        print(f"Stations         : {n_stations}")
        print(f"Records          : {n_records}")
        print(f"Date range       : {date_range}")
        print(f"Leap days        : {leap_str}")
        print(f"Missing values   : {missing_pct:.2f}%")
        print(f"Memory footprint : {mem_bytes:,} bytes "
            f"({mem_kb:.2f} KB / {mem_mb:.2f} MB)")
        print("="*40 + "\n")

    # ============================================================
    # STATION OPERATIONS
    # ============================================================

    def add_station(self,data,station_id = None,latitude = None,longitude = None,elevation = None):
        """Append data for a new station ('data') to the end of the data. This function can also be used to add the first station's data to a new ClimateDataset object. For temperature ClimateDatasets, data must be a tuple of lists in the order (tmax, tmin).

        Parameters:

        data (list): the list of values to be appended. 
        
        station_id (string): the ID of this station. Required if ClimateDataset already has metadata.
        
        latitude (float): the latitude value of this station. Required if ClimateDataset already has metadata.
        
        longitude (float): the longitude value of this station. Required if ClimateDataset already has metadata.
        
        elevation (integer): the elevation value of this station. Required if ClimateDataset already has metadata."""
        n_records = self.num_records()

        if self._dtype == "tmp":
            # Must be tuple/list of length 2
            if not isinstance(data, (list, tuple)) or len(data) != 2:
                raise ValueError("Temperature data must be a tuple (tmax, tmin).")

            tmax_vals, tmin_vals = data

            if not isinstance(tmax_vals, list) or not isinstance(tmin_vals, list):
                raise ValueError("Temperature data must contain lists of values.")

            if n_records > 0:
                if len(tmax_vals) != n_records or len(tmin_vals) != n_records:
                    raise ValueError("Temperature station data must match number of records.")

        else:
            # Single-variable dataset
            if not isinstance(data, list):
                raise ValueError("'data' must be a list of values.")
            if n_records > 0 and len(data) != n_records:
                raise ValueError("Station data must match number of records.")

        if self._dates:
            n_dates = len(self._dates["iso_dates"])
            if self._dtype == "tmp":
                if len(data[0]) != n_dates or len(data[1]) != n_dates:
                    raise ValueError("Station data length must match number of dates.")
            else:
                if len(data) != n_dates:
                    raise ValueError("Station data length must match number of dates.")

        if self._metadata:
            # if metadata exists, require only the keys that already exist
            if "id" in self._metadata and station_id is None:
                raise ValueError("station_id required.")
            if "lat" in self._metadata and latitude is None:
                raise ValueError("latitude required.")
            if "lon" in self._metadata and longitude is None:
                raise ValueError("longitude required.")
            if "elev" in self._metadata and elevation is None:
                raise ValueError("elevation required.")

            # station_id must be unique
            if "id" in self._metadata and station_id in self._metadata["id"]:
                raise ValueError(f"Station ID '{station_id}' already exists.")

        else:
            # Determine which metadata fields are allowed for this dataset type
            dtype = self._dtype
            allowed = self._allowed_metadata.get(dtype)

            # Collect provided metadata in a dict
            provided = {
                "id": station_id,
                "lat": latitude,
                "lon": longitude,
                "elev": elevation
            }

            # Check if user provided any metadata
            if any(provided[f] is not None for f in allowed):
                # If they provided some but not all allowed fields
                if not all(provided[f] is not None for f in allowed):
                    raise ValueError(
                        f"To initialize metadata for '{dtype}' data, you must provide all of: {', '.join(allowed)}.")

                # Initialize metadata dict with only allowed fields
                self._metadata = {f: [] for f in allowed}

        if self._metadata:
            if "id" in self._metadata:
                self._metadata["id"].append(station_id)
            if "lat" in self._metadata:
                self._metadata["lat"].append(latitude)
            if "lon" in self._metadata:
                self._metadata["lon"].append(longitude)
            if "elev" in self._metadata:
                self._metadata["elev"].append(elevation)

        if n_records == 0:
            # if dataset has no records, initialize rows
            if self._dtype == "tmp":
                tmax_vals, tmin_vals = data
                self._data["tmax"] = [[v] for v in tmax_vals]
                self._data["tmin"] = [[v] for v in tmin_vals]
            else:
                self._data[self._variables[0]] = [[v] for v in data]

        else:
            # if dataset has records, append to each row
            if self._dtype == "tmp":
                tmax_vals, tmin_vals = data
                for i in range(n_records):
                    self._data["tmax"][i].append(tmax_vals[i])
                    self._data["tmin"][i].append(tmin_vals[i])
            else:
                for i in range(n_records):
                    self._data[self._variables[0]][i].append(data[i])

        return self

    def drop_station(self, station):
        """Remove a specified station ('station') from the data.

        Parameters:

        station (integer, string): the index or ID of the station to be removed. If ClimateDataset has no metadata, the index must be given."""
        # Validate station existence
        if not self.station_exists(station):
            raise ValueError(f"Station '{station}' does not exist in ClimateDataset.")

        # Convert station to index
        if isinstance(station, str) and self._metadata:
            station = self._metadata["id"].index(station)
        
        # ids, lat, lon, elev, all records for both 
        keys = list(self._metadata.keys())
        for key in keys:
            del self._metadata[key][station]
        for var in self._variables:
            for rec in self._data[var]: # for each data record
                del rec[station]
        return self

    def drop_stations(self, stations=None, start=None, stop=None):
        """Remove multiple stations from the ClimateDataset by specifying a list of stations to remove or an index range.

        Parameters:

        stations (list): A list of station indices or station IDs. May be left as None to remove only by range.

        start (int): The starting station index for a range-based removal.

        stop (int): The ending station index (non-inclusive) for a range-based removal."""
        if stations is not None:
            if not isinstance(stations, (list, tuple)):
                raise TypeError("'stations' must be a list or tuple of station indices or IDs.")

            # Convert IDs to indices if needed
            idxs = []
            for st in stations:
                if not isinstance(stations, (list, tuple)):
                    raise TypeError("'stations' must be a list or tuple of station indices or IDs.")

                idxs = []
                for st in stations:
                    # Validate existence using your helper
                    if not self.station_exists(st):
                        raise ValueError(f"Station '{st}' does not exist in ClimateDataset.")

                    # Convert string ID → index
                    if isinstance(st, str):
                        st = self._metadata["id"].index(st)

                    idxs.append(st)
        else:
            # Range-based removal
            if start is None or stop is None:
                raise ValueError("Either 'stations' or both 'start' and 'stop' must be provided.")

            if not isinstance(start, int) or not isinstance(stop, int):
                raise TypeError("'start' and 'stop' must be integers.")

            # Cap stop at number of stations
            n = self.num_stations()
            if stop > n:
                stop = n

            if start < 0 or start >= stop:
                return self  # nothing to drop

            idxs = list(range(start, stop))

        idxs = sorted(set(idxs), reverse=True)

        for st in idxs:
            self.drop_station(st)

        return self

    def station_exists(self,station):
        """Determine if the specified station ('station') exists in the ClimateDataset object. Returns True or False.

        Parameters:
        
        station (integer, string): the index or ID of the station to be checked."""
        # when the station is specified as a string
        if self._metadata and isinstance(station,str):
            return station in self._metadata["id"]
        elif not self._metadata and isinstance(station,str):
            raise ValueError(f"ClimateDataset has no station metadata.")
        
        # when the station is specified as an integer
        elif isinstance(station,int):
            if station < 0:
                raise ValueError(f"Station index must be a positive integer.")
            if self._metadata:
                return station <= len(self._metadata["id"])-1
            else:
                for var in self._variables:
                    if station > len(self._data[var][0]) - 1:
                        return False
                return True
    
    def generate_station_ids(self,prefix = None):
        """Generate station IDs if the ClimateDataset does not already have metadata. ClimateDataset must have data to generate station IDs.
        
        Parameters:
        
        prefix (string): the prefix to add to each station number, if desired. If None, only string numerals will be used."""
        if self._metadata:
            raise ValueError(f"ClimateDataset already has station metadata.")
        if prefix is not None and not isinstance(prefix,str):
            raise ValueError(f"'prefix' must be a string.")
        nc = self.num_stations()
        if nc == 0:
            raise ValueError(f"ClimateDataset has no data to generate station IDs for.")
        if prefix is None:
            ids = [str(i) for i in range(1,nc+1)]
        else:
            ids = [prefix+str(i) for i in range(1,nc+1)]
        self._metadata = {"id": ids}
        return self

    # ============================================================
    # RECORD OPERATIONS
    # ============================================================

    def add_record(self,record, date = None):
        """Append a new record to the end of the data. Can be used to add a first record to an empty ClimateDataset. For temperature ClimateDatasets, must be a tuple of records in the order (tmax, tmin).

        Parameters:

        record (list): the record of values to be appended. If the ClimateDataset is not empty, the new record must be the same length as the number of stations.
        
        date (string): the ISO-format string of the date to be appended. If dates have already been set for the ClimateDataset, may be left as None."""
        ns = self.num_stations()
        if self._dtype == "tmp":
            if not isinstance(record, (list, tuple)):
                raise ValueError("Temperature record must be a tuple (tmax, tmin).")
            if len(record) != 2:
                raise ValueError("Temperature record must be a tuple (tmax, tmin).")
            if ns > 0 and (len(record[0]) != ns or len(record[1]) != ns):
                raise ValueError("Each temperature record must match number of stations.")
        else:
            if not isinstance(record, list):
                raise ValueError("'record' must be a list of values.")
            if ns > 0 and len(record) != ns:
                raise ValueError("New record must match number of stations.")
        if self._dates and date is None:
            n_dates = len(self._dates["iso_dates"])
            n_records = len(self._data[self._variables[0]]) if not self.is_empty() else 0
            if n_records + 1 > n_dates:
                raise ValueError("Record requires a date.")
            
        if date is not None:
            if self._dates and date in self._dates["iso_dates"]:
                raise ValueError(f"Date {date} already exists in the ClimateDataset.")

            dt = datetime.datetime.strptime(date, "%Y-%m-%d")
            j_date = dt.strftime("%Y%j")

            if not self._dates:
                self._dates = {"iso_dates": [date], "j_dates": [j_date]}
            else:
                self._dates["iso_dates"].append(date)
                self._dates["j_dates"].append(j_date)

        if self.is_empty():
            if self._dtype != "tmp":
                self._data[self._variables[0]] = [record]
            else:
                for i, var in enumerate(self._variables):
                    self._data[var] = [record[i]]
        else:
            if self._dtype != "tmp":
                self._data[self._variables[0]].append(record)
            else:
                for i, var in enumerate(self._variables):
                    self._data[var].append(record[i])

        return self
    
    def drop_record(self,record):
        """Remove a specified record ('record') from the data.

        Parameters:

        record (integer, string): the index or date of the record to be removed."""
        if not self.record_exists(record):
            raise ValueError(f"Record '{record}' does not exist in ClimateDataset.")
        if isinstance(record,str) and self._dates:
            record = self._dates["iso_dates"].index(record)
        for var in self._variables:
            del self._data[var][record]
        for key in list(self._dates.keys()):
            del self._dates[key][record]

        return self

    def record_exists(self,record):
        """Determine if the specified record ('record') exists in the ClimateDataset object. Returns True or False.

        Parameters:
        
        record (integer, string): the index or date to be checked. May be an integer index or an ISO-format date string."""
        if isinstance(record,int):
            if record < 0:
                raise ValueError("'record' must be a positive integer.")
            for var in self._variables:
                if self._data[var]:
                    return record < len(self._data[var])
                else:
                    raise ValueError("Data has not been set for variable '{var}'.")
        
        if isinstance(record, str):
            if self._dates:
                return record in self._dates["iso_dates"]
            else:
                raise ValueError("Dates have not been set for this ClimateDataset.")

    # ============================================================
    # CD-TO-CD OPERATIONS
    # ============================================================

    def extend(self,cd):
        """Append chronologically subsequent records from another ClimateDataset ('cd') to the end of this dataset. ClimateDatasets must be of the same variable, have the same number of stations, and dates must have been set for both ClimateDatasets.
        
        Parameters:
        
        cd (object): the ClimateDataset object to append records from."""
        if not isinstance(cd, _ClimateDataset):
            raise ValueError("'cd' must be a ClimateDataset object.")

        if not self._dates or not cd._dates:
            raise ValueError("Both ClimateDatasets must contain dates.")

        if self._dtype != cd._dtype:
            raise ValueError("ClimateDatasets must be the same data type.")

        if self.num_stations() != cd.num_stations():
            raise ValueError("ClimateDatasets must have the same number of stations.")

        last_self_date = self._dates["iso_dates"][-1]
        cd_dates = cd._dates["iso_dates"]

        # Find first index in cd where date > last_self_date
        start_idx = None
        for i, d in enumerate(cd_dates):
            if d > last_self_date:
                start_idx = i
                break

        # Nothing to append
        if start_idx is None:
            print("No new records to append (cd contains no dates after self).")
            return self

        self._dates["iso_dates"].extend(cd._dates["iso_dates"][start_idx:])
        self._dates["j_dates"].extend(cd._dates["j_dates"][start_idx:])

        for var in self._variables:
            self._data[var].extend(cd._data[var][start_idx:])

        return self
    
    def compare(self, cd):
        """Compare this ClimateDataset with another ClimateDataset object ('cd') and return a dictionary of structural differences. Results are ordered self and other.

        Parameters:

        cd (object): the ClimateDataset object to compare against."""
        if not isinstance(cd, _ClimateDataset):
            raise ValueError("'cd' must be a ClimateDataset object.")

        vars_self = list(self._variables)
        vars_cd   = list(cd._variables)

        var_match = vars_self == vars_cd
        vars_only_self = [v for v in vars_self if v not in vars_cd]
        vars_only_cd   = [v for v in vars_cd if v not in vars_self]

        stations_self = self.num_stations()
        stations_cd   = cd.num_stations()
        stations_match = stations_self == stations_cd

        # ----------------------------
        # Metadata fields
        # ----------------------------
        meta_self = list(self._metadata.keys()) if self._metadata else []
        meta_cd   = list(cd._metadata.keys()) if cd._metadata else []

        meta_common     = sorted(list(set(meta_self) & set(meta_cd)))
        meta_only_self  = sorted(list(set(meta_self) - set(meta_cd)))
        meta_only_cd    = sorted(list(set(meta_cd) - set(meta_self)))
        meta_match      = (meta_self == meta_cd)

        # ----------------------------
        # Records
        # ----------------------------
        recs_self = self.num_records()
        recs_cd   = cd.num_records()
        recs_match = recs_self == recs_cd

        # ----------------------------
        # Date ranges
        # ----------------------------
        if self._dates and cd._dates:
            range_self = (self._dates["iso_dates"][0], self._dates["iso_dates"][-1])
            range_cd   = (cd._dates["iso_dates"][0], cd._dates["iso_dates"][-1])
            range_match = range_self == range_cd
        else:
            range_self = None
            range_cd   = None
            range_match = False

        # ----------------------------
        # Build result dictionary
        # ----------------------------
        result = {
            "variables": {
                "self": vars_self,
                "cd": vars_cd,
                "match": var_match,
                "only_in_self": vars_only_self,
                "only_in_cd": vars_only_cd
            },
            "stations": {
                "self": stations_self,
                "cd": stations_cd,
                "match": stations_match
            },
            "metadata": {
                "self_fields": meta_self,
                "cd_fields": meta_cd,
                "common_fields": meta_common,
                "only_in_self": meta_only_self,
                "only_in_cd": meta_only_cd,
                "match": meta_match
            },
            "records": {
                "self": recs_self,
                "cd": recs_cd,
                "match": recs_match
            },
            "dates": {
                "self_range": range_self,
                "cd_range": range_cd,
                "range_match": range_match
            }
        }

        # ----------------------------
        # Print summary
        # ----------------------------
        print("\nClimateDataset Comparison Summary")
        print("---------------------------------")

        print("\nVariables:")
        print(f"  self: {vars_self}")
        print(f"  cd:   {vars_cd}")
        print(f"  match: {'yes' if var_match else 'no'}")

        print("\nStations:")
        print(f"  self: {stations_self}")
        print(f"  cd:   {stations_cd}")
        print(f"  match: {'yes' if stations_match else 'no'}")

        print("\nMetadata fields:")
        print(f"  self:  {meta_self if meta_self else 'None'}")
        print(f"  cd:    {meta_cd if meta_cd else 'None'}")
        print(f"  common: {meta_common if meta_common else 'None'}")
        if meta_only_self:
            print(f"  only in self: {meta_only_self}")
        if meta_only_cd:
            print(f"  only in cd:   {meta_only_cd}")
        print(f"  match: {'yes' if meta_match else 'no'}")

        print("\nRecords:")
        print(f"  self: {recs_self}")
        print(f"  cd:   {recs_cd}")
        print(f"  match: {'yes' if recs_match else 'no'}")

        print("\nDate ranges:")
        print(f"  self: {range_self}")
        print(f"  cd:   {range_cd}")
        print(f"  match: {'yes' if range_match else 'no'}")

        print("")

        return result
       
    def date_intersection(self,cd):
        """Determine if the dates of another ClimateDataset object ('cd') overlap with the dates of this dateset and return both ClimateDatasets filtered by the overlapping range. Returns a tuple of (filtered_cd1, filtered_cd2). If there is no overlap between the date ranges of the ClimateDatasets, a tuple of (None, None) is returned.
        
        Parameters:
        
        cd (object): the ClimateDataset object the operation will be performed on. The input ClimateDataset will not be altered by the operation."""
        if not isinstance(cd, _ClimateDataset):
            raise ValueError("'cd' must be a ClimateDataset object.")

        if not self._dates or not cd._dates:
            raise ValueError("Both ClimateDatasets must contain dates.")

        # Extract date ranges
        self_start = self._dates["iso_dates"][0]
        self_end   = self._dates["iso_dates"][-1]

        cd_start = cd._dates["iso_dates"][0]
        cd_end   = cd._dates["iso_dates"][-1]

        # Compute overlap
        latest_start = max(self_start, cd_start)
        earliest_end = min(self_end, cd_end)

        # No overlap
        if earliest_end < latest_start:
            return (None, None)

        # Perfect overlap → return copies
        if self_start == cd_start and self_end == cd_end:
            return (self.copy(), cd.copy())

        # Partial overlap → slice both datasets
        out_self = self.copy()
        out_cd   = cd.copy()

        # Helper to find index range
        def _find_indices(dates, start, end):
            # Find first index >= start
            i0 = next(i for i, d in enumerate(dates) if d >= start)
            # Find last index <= end
            i1 = next(i for i, d in enumerate(dates) if d > end) - 1 \
                if any(d > end for d in dates) else len(dates) - 1
            return i0, i1

        # Slice self
        s0, s1 = _find_indices(out_self._dates["iso_dates"], latest_start, earliest_end)
        out_self._dates["iso_dates"] = out_self._dates["iso_dates"][s0:s1+1]
        out_self._dates["j_dates"]   = out_self._dates["j_dates"][s0:s1+1]
        for var in out_self._variables:
            out_self._data[var] = out_self._data[var][s0:s1+1]

        # Slice cd
        c0, c1 = _find_indices(out_cd._dates["iso_dates"], latest_start, earliest_end)
        out_cd._dates["iso_dates"] = out_cd._dates["iso_dates"][c0:c1+1]
        out_cd._dates["j_dates"]   = out_cd._dates["j_dates"][c0:c1+1]
        for var in out_cd._variables:
            out_cd._data[var] = out_cd._data[var][c0:c1+1]

        return (out_self, out_cd)

    # ============================================================
    # FILTERING
    # ============================================================

    def filter_variable(self, condition, threshold, variable = None):
        """Filter the ClimateDataset by removing records whose values in a specified variable do not meet a threshold condition. Returns a new ClimateDataset object.

        Parameters:

        condition (string): The comparison operator used to evaluate each record date. Must be one of: "<", "<=", ">", ">=", "==", "!=".

        threshold (integer, float): the numeric threshold to evaluate each value in the specified variable against to determine inclusion in the filtered data.

        variable (string): the variable to filter by. For dataset types with only one variable (pcp, wnd, slr, hmd, pet), this may be left as None. For temperature ClimateDatasets ('tmp'), this must be either 'tmax' or 'tmin'."""
        # Validate dataset type and variable selection
        if self._dtype == "tmp":
            if variable not in ("tmax", "tmin"):
                raise ValueError("For temperature datasets, 'variable' must be either 'tmax' or 'tmin'.")
        else:
            # Single-variable dataset
            if variable is None:
                variable = self._variables[0]

        # Validate variable existence
        if variable not in self._variables:
            raise ValueError(f"Variable '{variable}' does not exist in ClimateDataset.")

        # Supported operators
        ops = {
            "<":  operator.lt,
            "<=": operator.le,
            ">":  operator.gt,
            ">=": operator.ge,
            "==": operator.eq,
            "!=": operator.ne
        }

        if condition not in ops:
            raise ValueError(f"Invalid condition '{condition}'. Must be one of {list(ops.keys())}.")

        # Validate threshold
        if not isinstance(threshold, (int, float)):
            raise TypeError("Threshold must be a numeric value.")

        op = ops[condition]

        # Create a copy to mutate
        cd = self.copy()

        # Determine which records to drop
        drop_indices = []
        values = cd._data[variable]

        for i, row in enumerate(values):
            # Drop the record if ANY station fails the predicate
            if not any(op(v, threshold) for v in row):
                drop_indices.append(i)

        # Drop records in reverse order
        for idx in reversed(drop_indices):
            cd.drop_record(idx)

        return cd

    def filter_date(self, condition, threshold):
        """Filter the ClimateDataset by removing records whose ISO dates do not meet a specified threshold condition. Returns a new ClimateDataset object.

        Parameters:
    
        condition (string): The comparison operator used to evaluate each record date. Must be one of: "<", "<=", ">", ">=", "==", "!=".

        threshold (string): The date string to compare against, in "YYYY-MM-DD" format."""
        # Validate date list
        if not self._dates or "iso_dates" not in self._dates:
            raise ValueError("ClimateDataset has no date information to filter.")

        # Validate threshold format
        if not isinstance(threshold, str) or len(threshold) != 10:
            raise ValueError("Threshold must be a date string in 'YYYY-MM-DD' format.")

        # Supported operators
        ops = {
            "<":  operator.lt,
            "<=": operator.le,
            ">":  operator.gt,
            ">=": operator.ge,
            "==": operator.eq,
            "!=": operator.ne
        }

        if condition not in ops:
            raise ValueError(f"Invalid condition '{condition}'. Must be one of {list(ops.keys())}.")

        op = ops[condition]

        # Create a copy to mutate
        cd = self.copy()

        # Determine which records to drop
        drop_indices = []
        for i, d in enumerate(cd._dates["iso_dates"]):
            if not isinstance(d, str) or len(d) != 10:
                continue
            if not op(d, threshold):
                drop_indices.append(i)

        # Drop records in reverse order to avoid index shifting
        for idx in reversed(drop_indices):
            cd.drop_record(idx)

        return cd

    def filter_metadata(self, key, condition, threshold):
        """Filter the ClimateDataset by removing stations whose metadata values do not meet a specified threshold condition. Returns a new ClimateDataset object.

        Parameters:

        key (string): the metadata key to filter by. Must be one of 'lat', 'lon', or 'elev'.

        condition (string): the condition placed upon each station's metadata value to determine inclusion in the filtered data. Must be one of "<", "<=", ">", ">=", "==", "!=".

        threshold (integer, float): the numeric threshold to evaluate each station's metadata value against to determine inclusion in the filtered data."""
        # Validate metadata availability
        if not self._metadata:
            raise ValueError("ClimateDataset has no metadata to filter.")

        # Allowed numeric metadata fields
        allowed_fields = ("lat", "lon", "elev")

        # Validate field
        if key not in allowed_fields:
            raise ValueError(
                f"Metadata key '{key}' is invalid. Must be one of {allowed_fields}."
            )

        # Validate threshold type
        if not isinstance(threshold, (int, float)):
            raise TypeError(f"Threshold for '{key}' must be a numeric value.")

        # Supported operators
        ops = {
            "<":  operator.lt,
            "<=": operator.le,
            ">":  operator.gt,
            ">=": operator.ge,
            "==": operator.eq,
            "!=": operator.ne
        }

        if condition not in ops:
            raise ValueError(
                f"Invalid condition '{condition}'. "
                f"Must be one of {list(ops.keys())}."
            )

        op = ops[condition]

        # Create a copy to mutate
        cd = self.copy()

        # Determine which stations to drop
        drop_indices = []
        values = cd._metadata[key]

        for i, v in enumerate(values):
            if not op(v, threshold):
                drop_indices.append(i)

        # Drop stations in reverse order
        for idx in reversed(drop_indices):
            cd.drop_station(idx)

        return cd

    def filter_extent(self, extent, method="inside"):
        """Filter the ClimateDataset by removing stations whose latitude and longitude coordinates fall outside or inside a specified bounding box. Returns a new ClimateDataset object.

        Parameters:

        extent (list, tuple): the bounding box given in the order (minx, miny, maxx, maxy), where minx and maxx are longitudes and miny and maxy are latitudes.

        method (string): the method to filter stations by. May be specified as either "inside" or "outside". If "inside", only stations whose coordinates fall within the bounding box are kept. If "outside", only stations whose coordinates fall outside the bounding box are kept."""
        # Validate metadata availability
        if not self._metadata:
            raise ValueError("ClimateDataset has no metadata to filter.")

        # Validate required fields
        if "lat" not in self._metadata or "lon" not in self._metadata:
            raise ValueError("ClimateDataset must contain 'lat' and 'lon' metadata.")

        # Validate extent
        if not isinstance(extent, (list, tuple)) or len(extent) != 4:
            raise ValueError("'extent' must be a list or tuple of four numeric values in the order (minx, miny, maxx, maxy).")

        minx, miny, maxx, maxy = extent

        if not all(isinstance(v, (int, float)) for v in extent):
            raise TypeError("All values in 'extent' must be numeric.")

        # Validate method
        if method not in ("inside", "outside"):
            raise ValueError("Method must be either 'inside' or 'outside'.")

        # Create a copy to mutate
        cd = self.copy()

        # Determine which stations to drop
        drop_indices = []
        lats = cd._metadata["lat"]
        lons = cd._metadata["lon"]

        for i, (lat, lon) in enumerate(zip(lats, lons)):
            inside = (minx <= lon <= maxx) and (miny <= lat <= maxy)

            # Drop logic depends on method
            if method == "inside":
                if not inside:
                    drop_indices.append(i)
            else:  # method == "outside"
                if inside:
                    drop_indices.append(i)

        # Drop stations in reverse order
        for idx in reversed(drop_indices):
            cd.drop_station(idx)

        return cd

    # ============================================================
    # CALCULATIONS AND STATISTICS
    # ============================================================

    def get_stat(self,stat):
        """Return the result of a cached statistical operation. For temperature ClimateDatasets, the results are returned in the order of (tmax, tmin).
        
        Parameters:
        
        stat (string): the name of the result to be returned."""
        for var in self._variables:
            if not stat in list(self._stats[var].keys()):
                raise ValueError(f"'{stat}' does not exist or has not been computed.")
        
        if self._dtype != "tmp":
            return self._stats[self._variables[0]][stat]
        else:
            return [self._stats[self._variables[0]][stat], self._stats[self._variables[1]][stat]]

    def get_stats(self):
        """Return the entire statistics cache as a dictionary. For temperature ClimateDatasets, the results are returned in the order of (tmax, tmin).
        
        Parameters:
        
        stat (string): the name of the result to be returned."""
        if self._dtype != "tmp":
            return self._stats[self._variables[0]]
        else:
            return [self._stats[self._variables[0]], self._stats[self._variables[1]]]

    def clear_stats_cache(self):
        """Clear all computed statistics from the cache."""
        if self._dtype != "tmp":
            self._stats = {self._dtype: {}}
        else:
            self._stats =  {"tmax": {},"tmin":{}}

    def station_stat(self,station,stat,decimals=2):
        """Calculate and return the specified descriptive statistic ('stat') of the specified station. Station statistics are not cached in the ClimateDataset object. For temperature ClimateDatasets, the results are returned in the order of (tmax, tmin).

        Parameters:

        station (integer, string): the index or ID of the station to calculate the statistic for.

        stat (string): the specific statistic to return. Possible statistics are "Count", "Unique Values", "First", "Last", "Sum", "Max", "Min", "Range", "Mean", "Median", "Mode", "IQ1", "IQ3", "IQR", "Standard Deviation", "Standard Error", "Variance", "Coefficient of Variation", "Skewness", and "Kurtosis"
        
        decimals (integer): the number of decimal places float values will be rounded to."""
        data = self.get_station(station,False)

        if self._dtype != "tmp":
            data = [d for d in data if d != self._invalid]
            return self._descriptive_stat(data,stat,decimals)
        else:
            data_tmax = [d for d in data[0] if d != self._invalid]
            data_tmin = [d for d in data[1] if d != self._invalid]
            return [self._descriptive_stat(data_tmax,stat,decimals), self._descriptive_stat(data_tmin,stat,decimals)]
  
    def stat_summary(self,stat,decimals = 2):
        """Calculate all descriptive statistics of the specified cached statistic ('stat') and return a dictionary of all summary statistics.

        Parameters:

        stat (string): the name of the result to be calculate summary for.

        decimals (integer): the number of decimal places float values will be rounded to."""
        for var in self._variables:
            if not stat in list(self._stats[var].keys()):
                raise ValueError(f"'{stat}' does not exist or has not been computed.")
            
        if self._dtype != "tmp":
            return self._summary_stats(self.get_stat(stat),decimals)
        else:
            stats = self.get_stat(stat)
            return [self._summary_stats(stats[0],decimals),self._summary_stats(stats[0],decimals)]

    def aggregate(self,interval,stat,name = None, decimals = 2):
        """Aggregate all stations in the ClimateDataset by the specified temporal interval ('interval') by the specified statistic ('stat'). Results are returned and cached in the ClimateDataset object. For temperature ClimateDatasets, the results are returned in the order of (tmax, tmin).
        
        Parameters:
        
        interval (string): the interval to aggregate stations by. Maybe specified as days, months, seasons, or years. The seasons interval returns a dictionary mapping of all season names and results (or a tuple of tmax, tmin seasonal results for temperature ClimateDatasets), while all other intervals return lists.
        
        stat (string): the specific statistic to calculate for each interval. Possible statistics are "Count", "Unique Values", "First", "Last", "Sum", "Max", "Min", "Range", "Mean", "Median", "Mode", "IQ1", "IQ3", "IQR", "Standard Deviation", "Standard Error", "Variance", "Coefficient of Variation", "Skewness", and "Kurtosis"
        
        name (string): the key name to give to the stat in the internal cache. If a name is not specified, the name of the stat will be used. If a statistic already exists in the cache with the same name, it will be overwritten.
        
        decimals (integer): the number of decimal places float values will be rounded to."""
        interval = interval.lower()
        if not self._dates:
            raise ValueError("ClimateDataset has no dates to aggregate with.")
        if interval not in ("days","months","seasons","years"):
            raise ValueError("'interval' must be one of: days, months, seasons, or years.")
        valid_stats = {
            "Count", "Unique Values", "First", "Last", "Sum", "Max", "Min", "Range", "Mean", "Median", "Mode",
            "IQ1", "IQ3", "IQR", "Standard Deviation", "Standard Error", "Variance",
            "Coefficient of Variation", "Skewness", "Kurtosis"
        }
        if not isinstance(stat, str):
            raise TypeError("'stat' must be a string.")
        if stat not in valid_stats:
            raise ValueError(f"Statistic '{stat}' is not recognized.")
        if name != None and not isinstance(name,str):
            raise ValueError("'name' must be a string if provided.")
        
        key_name = name if name is not None else stat
        
        if interval == "days":
            result = self._daily_agg(stat,decimals) # get a single list of daily values using whatever stat the user chooses. We don't need iso_dates since records are already daily
            if self._dtype != "tmp":
                self._stats[self._variables[0]][key_name] = result
            else:
                for i, var in enumerate(self._variables):
                    self._stats[var][key_name] = result[i]
            return result
        else: 
            # for aggregating beyond days, we need iso_dates and we need to average stations daily first before applying other stats aggregations
            daily_means = self._daily_agg("Mean",decimals) 
            dates = self._dates["iso_dates"]
            if interval == "months":
                if self._dtype != "tmp":
                    result = self._aggregate_month(dates,daily_means,stat,decimals)
                    self._stats[self._variables[0]][key_name] = result
                    return result
                else:
                    result = []
                    for i, var in enumerate(self._variables):
                        var_result = self._aggregate_month(dates,daily_means[i],stat,decimals)
                        self._stats[var][key_name] = var_result
                        result.append(var_result)
                    return tuple(result)
            elif interval == "seasons":
                if self._dtype != "tmp":
                    result = {}
                    for season_name, season in self._seasons.items():
                        season_key = season_name + "_" + key_name
                        season_result = self._aggregate_season(dates,daily_means,season,stat,decimals)
                        self._stats[self._variables[0]][season_key] = season_result
                        result[season_name] = season_result
                    return result
                else:
                    result = []
                    for i, var in enumerate(self._variables):
                        var_dict = {}
                        for season_name, season in self._seasons.items():
                            season_key = season_name + "_" + key_name
                            var_result = self._aggregate_season(dates,daily_means[i],season,stat,decimals)
                            self._stats[var][season_key] = var_result 
                            var_dict[season_name] = var_result
                        result.append(var_dict)
                    return tuple(result)
            elif interval == "years":
                if self._dtype != "tmp":
                    result = self._aggregate_year(dates,daily_means,stat,decimals)
                    self._stats[self._variables[0]][key_name] = result
                    return result
                else:
                    result = []
                    for i, var in enumerate(self._variables):
                        var_result = self._aggregate_year(dates,daily_means[i],stat,decimals)
                        self._stats[var][key_name] = var_result
                        result.append(var_result)
                    return tuple(result)

    def regression(self,stat1,stat2 = None, name = None, decimals = 2):
        """Calculate the equation of the regression line between an dependent variable ('stat1') and an independent variable ('stat2'). Results are cached as a dictionary, and a dictionary containing the intercept (key: intercept), slope (key: slope), r-squared (key: r_squared), standard error (key: std_error), and residuals (key: residuals) is returned. For temperature ClimateDatasets, results are returned in the order of (tmax, tmin).

        Parameters:

        stat1 (string): the name of a cached statistic in this ClimateDataset. This is the dependent variable of the regression.

        stat2 (string, list): the independent in the regression. If left as None, the regression is performed against time. If specified as a string, it must be the same of another cached statistic in the ClimateDataset. If specified as a list, it must be a list of numeric values of the same length as stat1.

        name (string): the key name to give to the stat in the internal cache. If a name is not specified, the name "regression" will be used. If a statistic already exists in the cache with the same name, it will be overwritten.
        
        decimals (integer): the number of decimal places float values will be rounded to."""
        y = self.get_stat(stat1)
        if stat2 == None and self._dtype != "tmp":
            x = [i for i in range(len(y))]
        if stat2 == None and self._dtype == "tmp":
            x = [i for i in range(len(y[0]))]
        if stat2 != None and not isinstance(stat2,(str, list)):
            raise TypeError("If supplied, 'stat2' must be specified as a string or a list.")
        if isinstance(stat2, str):
            x = self.get_stat(stat2)
        elif isinstance(stat2, list):
            x = stat2
        
        key_name = name if name is not None else "regression"

        def _regress(x, y):
            """Internal helper so we aren't duplicating regression logic twice."""
            if len(x) != len(y):
                raise ValueError("'stat1' and 'stat2' must be the same length.")
            
            clean_x = []
            clean_y = []

            for xi, yi in zip(x, y):
                if xi != self._invalid and yi != self._invalid:
                    clean_x.append(xi)
                    clean_y.append(yi)
            
            x = clean_x
            y = clean_y

            xmean = sum(x) / len(x)
            ymean = sum(y) / len(y)

            x_sqr_sum = 0
            x_sqr_sum2 = 0
            y_sqr_sum = 0

            for i in range(len(x)):
                x_sqr_sum += (x[i] - xmean) * (y[i] - ymean)
                x_sqr_sum2 += (x[i] - xmean) ** 2
                y_sqr_sum += (y[i] - ymean) ** 2

            b1 = x_sqr_sum / x_sqr_sum2
            b0 = ymean - (b1 * xmean)

            y_est = [(b1 * xi) + b0 for xi in x]

            y_est_sum = sum((ye - ymean) ** 2 for ye in y_est)
            y_err_sum = sum((y_est[i] - y[i]) ** 2 for i in range(len(y)))
            std_err = (y_err_sum / (len(y) - 2)) ** 0.5

            residuals = [round(y[i] - y_est[i], decimals) for i in range(len(y))]

            return {
                "intercept": round(b0, decimals),
                "slope": round(b1, decimals),
                "r_squared": round(y_est_sum / y_sqr_sum, decimals),
                "std_error": round(std_err, decimals),
                "residuals": residuals
            }

        if self._dtype != "tmp":
            result = _regress(x,y)
            self._stats[self._variables[0]][key_name] = result
            return result
        else:
            result = []

            # y is [y_tmax, y_tmin]
            y_tmax, y_tmin = y

            # Determine x_tmax and x_tmin based on stat2 type
            if stat2 is None:
                # Same x for both
                x_tmax = x
                x_tmin = x

            elif isinstance(stat2, str):
                # x is [x_tmax, x_tmin]
                x_tmax, x_tmin = x

            elif isinstance(stat2, list):
                # Same external list for both
                x_tmax = x
                x_tmin = x

            # Perform regressions for tmax and tmin
            x_lists = [x_tmax, x_tmin]
            y_lists = [y_tmax, y_tmin]

            for i, var in enumerate(self._variables):
                var_result = _regress(x_lists[i], y_lists[i])
                self._stats[var][key_name] = var_result
                result.append(var_result)

            return tuple(result)

    def fit(self,stat, stat_model, name = None, decimals=2):
        """Calculate predicted y-values using a cached linear regression model. Results are cached and returned. For temperature ClimateDatasets, results are returned in the order of (tmax, tmin).

        Parameters:

        stat (string): the name of the previously calculated statistical result to predict values for.

        stat_model (string): the name of the previously calculated regression model.

        name (string): the key name to give to the stat in the internal cache. If a name is not specified, the name "predicted" will be used. If a statistic already exists in the cache with the same name, it will be overwritten.

        decimals (integer): the number of decimal places predicted values will be rounded to."""
        stat = self.get_stat(stat)
        stat_model = self.get_stat(stat_model)

        key_name = name if name is not None else "predicted"

        if self._dtype != "tmp":
            b0 = stat_model["intercept"]
            b1 = stat_model["slope"]

            predicted = []
            for xi in stat:
                if xi == self._invalid:
                    predicted.append(self._invalid)
                else:
                    predicted.append(round(b0 + b1 * xi, decimals))

            self._stats[self._variables[0]][key_name] = predicted
            return predicted
        else:
            y_tmax, y_tmin = stat

            # model is (tmax_model, tmin_model)
            model_tmax, model_tmin = stat_model

            b0_tmax = model_tmax["intercept"]
            b1_tmax = model_tmax["slope"]

            b0_tmin = model_tmin["intercept"]
            b1_tmin = model_tmin["slope"]

            predicted_tmax = []
            predicted_tmin = []

            # Predict tmax
            for xi in y_tmax:
                if xi == self._invalid:
                    predicted_tmax.append(self._invalid)
                else:
                    predicted_tmax.append(round(b0_tmax + b1_tmax * xi, decimals))

            # Predict tmin
            for xi in y_tmin:
                if xi == self._invalid:
                    predicted_tmin.append(self._invalid)
                else:
                    predicted_tmin.append(round(b0_tmin + b1_tmin * xi, decimals))

            # Cache results
            self._stats["tmax"][key_name] = predicted_tmax
            self._stats["tmin"][key_name] = predicted_tmin

            return (predicted_tmax, predicted_tmin)

    def correlation(self, stat1, stat2, name=None, decimals=2):
        """Calculate Pearson's correlation coefficient between a cached statistic ('stat1') and a second variable ('stat2'). Results are cached and returned. For temperature ClimateDatasets, results are returned in the order of (tmax, tmin).

        Parameters:

        stat1 (string): the name of a cached statistic in this ClimateDataset. This is the first variable in the correlation.

        stat2 (string, list): the second variable. If specified as a string, it must be the name of another cached statistic in the ClimateDataset. If specified as a list, it must be a list of numeric values of the same length as stat1.

        name (string): the key name to give to the stat in the internal cache. If a name is not specified, the name "correlation" will be used. If a statistic already exists in the cache with the same name, it will be overwritten.

        decimals (integer): the number of decimal places float values will be rounded to."""
        key_name = name if name is not None else "correlation"

        # Retrieve stat1
        y = self.get_stat(stat1)

        # Resolve stat2
        if self._dtype != "tmp":
            if isinstance(stat2, str):
                x = self.get_stat(stat2)
            elif isinstance(stat2, list):
                x = stat2
            else:
                raise TypeError("'stat2' must be a string or a list.")

        else:
            y_tmax, y_tmin = y

            if isinstance(stat2, str):
                x_vals = self.get_stat(stat2)
                x_tmax, x_tmin = x_vals
            elif isinstance(stat2, list):
                x_tmax = x_tmin = stat2
            else:
                raise TypeError("'stat2' must be a string or a list.")

        # Internal helper for correlation
        def _corr(x, y):
            clean_x = []
            clean_y = []
            for xi, yi in zip(x, y):
                if xi != self._invalid and yi != self._invalid:
                    clean_x.append(xi)
                    clean_y.append(yi)

            x = clean_x
            y = clean_y

            if len(x) != len(y):
                raise ValueError("'stat1' and 'stat2' must be the same length after removing invalid values.")
            if len(x) < 3:
                raise ValueError("Not enough valid data points to calculate correlation.")

            n = len(x)
            xmean = sum(x) / n
            ymean = sum(y) / n

            covar = 0
            sum_sqr_x = 0
            sum_sqr_y = 0

            for i in range(n):
                dx = x[i] - xmean
                dy = y[i] - ymean
                covar += dx * dy
                sum_sqr_x += dx ** 2
                sum_sqr_y += dy ** 2

            correlation = covar / (math.sqrt(sum_sqr_x) * math.sqrt(sum_sqr_y))
            covariance = covar / (n - 1)

            return {
                "correlation": round(correlation, decimals),
                "covariance": round(covariance, decimals)
            }

        if self._dtype != "tmp":
            result = _corr(x, y)
            self._stats[self._variables[0]][key_name] = result
            return result
        else:
            result_tmax = _corr(x_tmax, y_tmax)
            result_tmin = _corr(x_tmin, y_tmin)

            self._stats["tmax"][key_name] = result_tmax
            self._stats["tmin"][key_name] = result_tmin

            return (result_tmax, result_tmin)

    def rolling_stat(self, stat, window, method, name=None, decimals=2):
        """Calculate rolling descriptive statistics for a cached statistic ('stat') using a trailing window. Results are cached and returned. For temperature ClimateDatasets, results are returned in the order of (tmax, tmin).

        Parameters:

        stat (string): the name of a cached statistic in this ClimateDataset.

        window (integer): the number of previous values (including the current one) to include in each rolling window.

        method (string): the descriptive statistic to compute for each window. Possible statistics are "Count", "Unique Values", "First", "Last", "Sum", "Max", "Min", "Range", "Mean", "Median", "Mode", "IQ1", "IQ3", "IQR", "Standard Deviation", "Standard Error", "Variance", "Coefficient of Variation", "Skewness", and "Kurtosis"

        name (string): the key name to give to the stat in the internal cache. If a name is not specified, the name of the method will be used. If a statistic already exists in the cache with the same name, it will be overwritten.

        decimals (integer): the number of decimal places float values will be rounded to."""

        if not isinstance(window, int) or window <= 0:
            raise ValueError("Window size must be a positive integer.")

        key_name = name if name is not None else method

        # Retrieve the stat
        stat = self.get_stat(stat)

        # Internal helper for rolling stats
        def _rolling_list(data):
            n = len(data)
            output = []

            for i in range(n):
                # Extract trailing window
                window_vals = data[max(0, i - window + 1) : i + 1]

                # Drop invalid values
                clean_vals = [v for v in window_vals if v != self._invalid]

                # If not enough valid values to compute the stat, result is invalid
                try:
                    result = self._descriptive_stat(clean_vals, method, decimals)
                except Exception:
                    output.append(self._invalid)
                    continue

                output.append(result)

            return output

        if self._dtype != "tmp":
            result = _rolling_list(stat)
            self._stats[self._variables[0]][key_name] = result
            return result
        else:
            vals_tmax, vals_tmin = stat

            result_tmax = _rolling_list(vals_tmax)
            result_tmin = _rolling_list(vals_tmin)

            self._stats["tmax"][key_name] = result_tmax
            self._stats["tmin"][key_name] = result_tmin

            return (result_tmax, result_tmin)

    # ============================================================
    # DATE OPERATIONS
    # ============================================================

    def get_dates(self,interval="Days"):
        """Return a list of dates with the specified interval.
        
        Parameters:
        
        interval (string): the interval of the dates to return. May be specified as "Days", "Months", or "Years"."""
        if not self._dates:
            raise ValueError("ClimateDataset has no dates.")
        if not isinstance(interval,str):
            raise ValueError("'interval' must be a string.")
        if interval.lower() not in ["days","months","years"]:
            raise ValueError("'interval' must be one of 'Days', 'Months', or 'Years'")
        
        if interval.lower() == "days":
            return self._dates["iso_dates"]
        elif interval.lower() == "months":
            seen = set()
            months = []
            for d in self._dates["iso_dates"]:
                year = d[0:4]
                month = d[5:7]
                key = (year, month)
                if key not in seen:
                    seen.add(key)
                    months.append(int(month))
            return months
        elif interval.lower() == "years":
            seen = set()
            years = []
            for d in self._dates["iso_dates"]:
                year = d[0:4]
                if year not in seen:
                    seen.add(year)
                    years.append(int(year))
            return years

    def set_dates(self,dates, has_leap_days = True):
        """Set the ClimateDataset dates to a list of dates ('dates') in ISO-format, i.e. yyyy-mm-dd.
        
        Parameters:
        
        dates (list): the list of dates strings to set. Dates must be in ISO-format.
        
        has_leap_days (Boolean): flag to indicate if dates have leap days."""
        if not all(isinstance(d, str) for d in dates):
            raise ValueError("All dates must be strings in 'yyyy-mm-dd' format.")
        if self._dtype != "tmp": #for all data other than temperature
            if self._data and not len(dates) == self.num_records():
                raise ValueError("The length of 'dates' must be equal to the number of records.")
        else:
            num_recs = self.num_records()
            for i, var in enumerate(self._variables):
                if self._data[var] and not len(dates) == num_recs[i]:
                    raise ValueError("The length of 'dates' must be equal to the number of records.")
        self._dates["iso_dates"] = dates
        self._dates["j_dates"] = self._generate_day_range_julian(dates[0],dates[-1], not has_leap_days)
        return self

    def get_seasons(self):
        """Return the season mappings dictionary."""
        return self._seasons

    def set_seasons(self,seasons):
        """Set the seasons mapping dictionary to be used for seasonal aggregation.
        
        Parameters:
        
        seasons (dictionary): the dictionary of season keys and lists of seasonal months to be used for seasonal aggregation."""
        if not isinstance(seasons,dict):
            raise ValueError("'seasons' must be a dictionary of season mappings.")
        self._seasons = seasons

    def generate_day_range(self,start,end, as_list = False, ignore_leap_days = False):
        """Generate a list of daily dates in a yyyy-mm-dd format within the specified range and set the dates of the ClimateDataset. Can be returned as a list of dates instead.

        Parameters:

        start (string): the starting date in the date range. Must be in a "yyyy-mm-dd" format. Any character may be used to separate date parts, but separators must be the same between start and end dates.
        
        end (string): the ending date in the date range. Date range is inclusive. Must be in a "yyyy-mm-dd" format. A hyphen "-", forward slash "/", or space " " may be used to separate date parts.
        
        as_list (Boolean): flag to indicate if generated dates will be returned as a list. If False, dates will be used to set the ClimateDataset dates.
        
        ignore_leap_days (Boolean): flag to indicate if leap days will be included."""
        if not as_list and self._dates:
            raise ValueError("ClimateDataset already has dates.")
        
        # detect separator by finding the first non-digit character
        sep_start = next((ch for ch in start if not ch.isdigit()), None)
        sep_end = next((ch for ch in end if not ch.isdigit()), None)

        if sep_start is None or sep_end is None:
            raise ValueError("Dates must contain a separator between year, month, and day.")
        if sep_start != sep_end:
            raise ValueError("Start and end dates must use the same separator.")
        if not isinstance(start, str) or not isinstance(end, str):
            raise ValueError("Start and end dates must be strings in 'yyyy-mm-dd' format.")

        d_sep = sep_start
        start_dt = datetime.datetime.strptime(start, f"%Y{d_sep}%m{d_sep}%d")
        end_dt = datetime.datetime.strptime(end, f"%Y{d_sep}%m{d_sep}%d")

        date_generated = [start_dt + datetime.timedelta(days=x) for x in range((end_dt - start_dt).days + 1)]

        # optional leap-day removal
        if ignore_leap_days:
            date_generated = [d for d in date_generated if not (d.month == 2 and d.day == 29)]

        # convert to ISO strings
        dates = [d.strftime(f"%Y{d_sep}%m{d_sep}%d") for d in date_generated]

        if as_list:
            return dates
        else:
            self._dates = {"j_dates": self._generate_day_range_julian(start,end, ignore_leap_days), "iso_dates": dates}
            return self
   
    def get_date_range(self):
        """Return a tuple of (start date, end date) from the ClimateDataset dates.
        
        Parameters:
        
        vals (list): the list of dates the operation will be performed on. The input list will not be altered by the operation."""
        if not self._dates:
            raise ValueError("ClimateDataset has no dates.")

        d = self._dates["iso_dates"]
        return min(d),max(d)

    def check_date_continuity(self):
        """Check whether ClimateDataset dates forms a continuous, gap-free daily sequence from the earliest date to the latest date and return True or False."""
        if not self._dates:
            raise ValueError("ClimateDataset has no dates.")

        # Sort dates and get range
        sorted_dates = sorted(self._dates["iso_dates"])
        start, end = sorted_dates[0],sorted_dates[1]

        full_range = self.generate_day_range(start, end, True)

        return len(full_range) == len(sorted_dates)

    def add_leap_days(self):
        """Insert missing leap-day (Feb 29) records into the ClimateDataset. Feb 29 values are computed as the average of Feb 28 and Mar 1. If the dataset ends on Feb 28, Feb 29 is appended with values copied from Feb 28."""
        if not self._dates:
            raise ValueError("ClimateDataset has no dates.")

        iso_dates = self._dates["iso_dates"]
        j_dates = self._dates["j_dates"]

        # Helper to parse dates
        def _parse(date_str):
            sep = next((ch for ch in date_str if not ch.isdigit()), None)
            return datetime.datetime.strptime(date_str, f"%Y{sep}%m{sep}%d"), sep

        # Build a mapping from YYYY to indices of Feb 28 and Mar 1
        year_info = {}

        for i, d in enumerate(iso_dates):
            dt, sep = _parse(d)
            y = dt.year
            if y not in year_info:
                year_info[y] = {"feb28": None, "mar01": None}

            if dt.month == 2 and dt.day == 28:
                year_info[y]["feb28"] = i
            elif dt.month == 3 and dt.day == 1:
                year_info[y]["mar01"] = i

        # We will accumulate insertions and apply them after scanning
        insertions = []  # list of (insert_index, year)

        for year, info in year_info.items():
            feb28 = info["feb28"]
            mar01 = info["mar01"]

            # If Feb 29 already exists, skip
            if any(d.startswith(f"{year}-02-29") for d in iso_dates):
                continue

            # Case 1: Feb 28 and Mar 1 exist, insert between them
            if feb28 is not None and mar01 is not None:
                insertions.append((mar01, year))

            # Case 2: Dataset ends on Feb 28, append Feb 29
            elif feb28 is not None and feb28 == len(iso_dates) - 1:
                insertions.append((len(iso_dates), year))

        # Apply insertions in order
        # Important: sort by index so earlier insertions don't shift later ones
        insertions.sort(key=lambda x: x[0])

        for insert_idx, year in insertions:
            # Determine separator from any existing date
            _, sep = _parse(iso_dates[0])

            # Build ISO and Julian date strings
            iso_new = f"{year}{sep}02{sep}29"
            dt_new = datetime.datetime(year, 2, 29)
            jul_new = f"{year}{dt_new.timetuple().tm_yday:03d}"

            # Insert dates
            iso_dates.insert(insert_idx, iso_new)
            j_dates.insert(insert_idx, jul_new)

            # Insert data rows
            if self._dtype == "tmp":
                # Temperature dataset
                feb28_idx = insert_idx - 1
                mar01_idx = insert_idx + 1 if insert_idx + 1 < len(iso_dates) else None

                for var in self._variables:
                    if mar01_idx is not None:
                        # Average of Feb 28 and Mar 1
                        before = self._data[var][feb28_idx]
                        after = self._data[var][mar01_idx]
                        inv = self._invalid
                        new_row = []
                        for b, a in zip(before, after):
                            if b != inv and a != inv:
                                new_row.append((b + a) / 2)
                            elif b != inv:
                                new_row.append(b)
                            elif a != inv:
                                new_row.append(a)
                            else:
                                new_row.append(inv)
                    else:
                        # Copy Feb 28
                        new_row = self._data[var][feb28_idx][:]
                    self._data[var].insert(insert_idx, new_row)
            else:
                # Single-variable dataset
                feb28_idx = insert_idx - 1
                mar01_idx = insert_idx + 1 if insert_idx + 1 < len(iso_dates) else None

                var = self._variables[0]

                if mar01_idx is not None:
                    before = self._data[var][feb28_idx]
                    after = self._data[var][mar01_idx]
                    inv = self._invalid
                    new_row = []
                    for b, a in zip(before, after):
                        if b != inv and a != inv:
                            new_row.append((b + a) / 2)
                        elif b != inv:
                            new_row.append(b)
                        elif a != inv:
                            new_row.append(a)
                        else:
                            new_row.append(inv)
                else:
                    new_row = self._data[var][feb28_idx][:]

                self._data[var].insert(insert_idx, new_row)

        return self

    def drop_leap_days(self):
        """Remove all leap-day (Feb 29) records and dates from the ClimateDataset."""
        if not self._dates:
            raise ValueError("ClimateDataset has no dates.")

        iso_dates = self._dates["iso_dates"]
        j_dates = self._dates["j_dates"]

        # Helper to detect Feb 29 regardless of separator
        def _is_leap_day(date_str):
            sep = next((ch for ch in date_str if not ch.isdigit()), None)
            if sep is None:
                raise ValueError(f"Invalid date format: {date_str}")
            dt = datetime.datetime.strptime(date_str, f"%Y{sep}%m{sep}%d")
            return dt.month == 2 and dt.day == 29

        # Indices to keep (non-leap days)
        keep_idx = [i for i, d in enumerate(iso_dates) if not _is_leap_day(d)]

        # If no leap days, nothing to do
        if len(keep_idx) == len(iso_dates):
            return self

        # Filter dates
        self._dates["iso_dates"] = [iso_dates[i] for i in keep_idx]
        self._dates["j_dates"] = [j_dates[i] for i in keep_idx]

        # If there is no data yet, we're done
        if not self._data:
            return self

        # Filter data rows for each variable (row-major)
        for var in self._variables:
            self._data[var] = [self._data[var][i] for i in keep_idx]

        return self

    # ============================================================
    # CSV OUTPUT
    # ============================================================

    def metadata_to_csv(self, filename):
        """Write all station metadata to a CSV file. Does not honour the output directory or the overwrite state stored in the SWATClimate object.
        
        Parameters:
        
        filename (string): the filename of the CSV to write. Include the output file path in the string or prepend sc.get_out_dir() to the filename."""

        if not self._metadata:
            raise ValueError("This ClimateDataset contains no station metadata.")

        # Normalize filename to .csv
        base = os.path.basename(filename)
        root, _ = os.path.splitext(base)
        filename = os.path.join(os.path.dirname(filename), root + ".csv")

        fields = list(self._metadata.keys())
        total = self.num_stations()

        rows = []
        rows.append(["index"] + fields)

        for i in range(total):
            row = [str(i)]
            for f in fields:
                row.append(str(self._metadata[f][i]))
            rows.append(row)

        output = "\n".join(",".join(row) for row in rows) + "\n"
        with open(filename, "w", encoding="utf-8") as f:
            f.write(output)

    def station_to_csv(self, station, filename):
        """Write the time series for a single station to a CSV file. Does not honour the output directory or the overwrite state stored in the SWATClimate object.
        Parameters:
        
        station (string, integer): the string ID or the index of the station to write.
        
        filename (string): the filename of the CSV to write. Include the output file path in the string or prepend sc.get_out_dir() to the filename."""
        if not self._dates:
            raise ValueError("This ClimateDataset has no dates and cannot be exported.")

        iso_dates = self._dates["iso_dates"]
        total_dates = len(iso_dates)

        if isinstance(station, int):
            if station < 0 or station >= self.num_stations():
                raise IndexError(f"Station index {station} is out of range.")
        elif isinstance(station, str):
            if not self._metadata:
                raise ValueError("ClimateDataset has no metadata. Provide an integer index instead of a string ID.")
            if station not in self._metadata["id"]:
                raise ValueError(f"Station ID '{station}' not found in metadata.")
        else:
            raise TypeError("Station must be an integer index or a string station ID.")
        
        if isinstance(station,str):
            station = self._metadata["id"].index(station)

        base = os.path.basename(filename)
        root, _ = os.path.splitext(base)
        filename = os.path.join(os.path.dirname(filename), root + ".csv")

        vars_list = list(self._variables)
        vars_list_with_units = [f"{v} ({self._unit})" for v in vars_list]

        rows = []

        # Header: date + variables (with optional units)
        header = ["date"] + vars_list_with_units
        rows.append(header)

        # Data rows
        for i in range(total_dates):
            row = [iso_dates[i]]
            for var in vars_list:
                row.append(str(self._data[var][i][station]))
            rows.append(row)

        output = "\n".join(",".join(row) for row in rows) + "\n"
        with open(filename, "w", encoding="utf-8") as f:
            f.write(output)

    def stats_to_csv(self, interval, stats, filename):
        """Write one or more cached statistics to a CSV file using the specified date interval. Does not honour the output directory or the overwrite state stored in the SWATClimate object.

        Parameters:

        stats (string, list): the name of a cached statistic or a list of cached statistic names to export. All statistics must have the same length.

        interval (string): the date interval to use for the output. May be specified as "Days", "Months", or "Years". The interval must produce a date list with the same length as the statistics being exported.

        filename (string): the filename of the CSV to write. Include the output file path in the string or prepend sc.get_out_dir() to the filename."""
        # Normalize stats to list
        if isinstance(stats, str):
            stats = [stats]
        elif not isinstance(stats, list):
            raise TypeError("'stats' must be a string or a list of strings.")

        # Retrieve and validate stats
        stat_values = []
        for s in stats:
            vals = self.get_stat(s)
            stat_values.append(vals)

        # Determine expected length
        if self._dtype != "tmp":
            lengths = {len(v) for v in stat_values}
            if len(lengths) != 1:
                raise ValueError("All statistics must have the same length.")
            expected_len = lengths.pop()
        else:
            lengths = {len(v[0]) for v in stat_values}
            if len(lengths) != 1:
                raise ValueError("All statistics must have the same length.")
            expected_len = lengths.pop()

        # Get dates
        dates = self.get_dates(interval)
        if len(dates) != expected_len:
            raise ValueError("Date interval length does not match statistic length.")

        # Normalize filename to .csv
        base = os.path.basename(filename)
        root, _ = os.path.splitext(base)
        filename = os.path.join(os.path.dirname(filename), root + ".csv")

        # Build header
        if self._dtype != "tmp":
            header = ["date"] + stats
        else:
            header = ["date"]
            for s in stats:
                header.append(f"tmax_{s}")
                header.append(f"tmin_{s}")

        rows = [header]

        # Build rows
        for i in range(expected_len):
            row = [str(dates[i])]

            if self._dtype != "tmp":
                for vals in stat_values:
                    row.append(str(vals[i]))
            else:
                for vals in stat_values:
                    row.append(str(vals[0][i]))  # tmax
                    row.append(str(vals[1][i]))  # tmin

            rows.append(row)

        # Write file in one fast operation
        output = "\n".join(",".join(row) for row in rows) + "\n"
        with open(filename, "w", encoding="utf-8") as f:
            f.write(output)

    # ============================================================
    # PLOTS
    # ============================================================

    def scatter_plot(self,x_var, y_vars,title="Scatter Plot",x_label="Independent Variable",y_label="Dependent Variable",num_ticks=5,point_size=3,point_colour=None, point_style=None,trendline=False,trend_colour=None,legend=False,point_labels=None,tooltip_threshold=100,margin=60, filename="scatter_plot.html",open_browser=False):
        """Create a scatter plot for a single independent variable ('x_var') and one or more dependent variables ('y_vars') and configure plot elements.

        Parameters:

        x_var (list): the independent variable to be visualized. May be the key of a cached statistic or a date interval. To pass a date interval, use the string "date:interval". Possible intervals include "date:days", "date:months", and "date:years".

        y_vars (string, list): the dependent variable(s) to be visualized. May be a key of a cached statistic, or a list of statistic keys. Each series must match the length of x_var.

        title (string): the title of the scatter plot. 

        x_label (string): the label of the x axis.

        y_label (string): the label of the y axis. 

        num_ticks (integer): the number of tick marks to draw on each axis.

        point_size (integer): the radius of points on the plot (in pixels).

        point_colour (string, list): if a single dependent variable is given, this should be a single string representing the colour of the points. If multiple dependent variables are given, this should be a list of strings corresponding to the colour of each variable. If no colours are specified or the number of specified colours does not equal the number of dependent variables, random colours will be generated. Colours may be specified as a common colour name or hex code.

        point_style (string, list): the shape of points. May be specified as "circle", "diamond", "square", or "triangle". If a single dependent variable is given, this should be a single string representing the style of the points. If multiple dependent variables are given, this should be a list of strings corresponding to the style of each variable. If no styles are specified or the number of specified styles does not equal the number of dependent variables, random styles will be generated.

        trendline (Boolean): flag to indicate if trend lines for each dependent variable will be calculated and displayed.

        trend_colour (string, list): if a single dependent variable is given, this should be a single string representing the colour of the trend line. If multiple dependent variables are given, this should be a list of strings corresponding to the colour of each trend line. If no colours are specified or the number of specified colours does not equal the number of dependent variables, random colours will be generated. Colours may be specified as a common colour name or hex code.
        
        legend (Boolean): flag to indicate if a legend will be displayed.

        point_labels (string, list): if a single dependent variable is given, this should be a single string representing the label of the points. If multiple dependent variables are given, this should be a list of strings representing the labels of each variable. If no labels are given, generic labels will be generated. A legend must be created to view point labels.

        tooltip_threshold (integer): the maximum number of points per series for which explicit hover-based tooltips are included.
        
        margin (integer): the margin size (in pixels) around the plot area. 
        
        filename (string): the name of the output file. Include the output file path in the string or prepend sc.get_out_dir() to the filename.

        open_browser (Boolean): flag to indicate if the generated file should be automatically opened in the default web browser."""
        x_is_date = False
        if "date:" in x_var:
            if not self._dates:
                raise ValueError("ClimateDataset has no dates.")
            if not x_var in ["date:days","date:months","date:years"]:
                raise ValueError("Date interval must be one of: date:days, date:months, date:years.")
            if x_var == "date:days":
                dates = self.get_dates("Days")
            if x_var == "date:months":
                dates = self.get_dates("Months")
            if x_var == "date:years":
                dates = self.get_dates("Years")
            x_var = [i for i in range(len(dates))]
            date_ticks = [dates[i] for i in self._compute_categorical_ticks(len(dates),num_ticks)]
            x_is_date = True
        else:
            x_var = self.get_stat(x_var)
        
        if isinstance(y_vars,str):
            y_vars = [y_vars]
        
        y_vars = [self.get_stat(var) for var in y_vars]
        if len(y_vars) == 1:
            y_vars = y_vars[0]

        is_flat = all(isinstance(v, (int, float)) for v in y_vars)
        is_nested = all(isinstance(v, list) for v in y_vars)
        if not is_flat and not is_nested:
            raise ValueError("'y_vars' must be a list of numeric values or a list of lists of numeric values.")
        if is_flat:
            if len(y_vars) != len(x_var):
                raise ValueError("The dependent variable series in 'y_vars' must match the length of 'x_var'.")
            num_series = 1
        else:
            if any(len(series) != len(x_var) for series in y_vars):
                raise ValueError("Each dependent variable series in 'y_vars' must match the length of 'x_var'.")
            for series in y_vars:
                if not all(isinstance(v, (int, float)) for v in series):
                    raise ValueError("All values in each dependent variable series must be numeric (int or float).")
            num_series = len(y_vars)
        if not isinstance(title, str):
            raise ValueError("'title' must be a string.")
        if not isinstance(x_label, str):
            raise ValueError("'x_label' must be a string.")
        if not isinstance(y_label, str):
            raise ValueError("'y_label' must be a string.")
        if not isinstance(num_ticks, int) or num_ticks <= 0:
            raise ValueError("'num_ticks' must be a positive integer.")
        if not isinstance(point_size, int) or point_size <= 0:
            raise ValueError("'point_size' must be a positive integer.")
        if point_colour is not None:
            if isinstance(point_colour, list):
                if len(point_colour) != num_series:
                    raise ValueError("If 'point_colour' is a list, it must match the number of dependent variable series.")
                if not all(isinstance(c, str) for c in point_colour):
                    raise ValueError("All entries in 'point_colour' must be strings representing colours.")
            elif not isinstance(point_colour, str):
                raise ValueError("'point_colour' must be a string or a list of strings.")
        valid_styles = {"circle", "square", "diamond", "triangle"}
        if point_style is not None:
            if isinstance(point_style, list):
                if len(point_style) != num_series:
                    raise ValueError("If 'point_style' is a list, it must match the number of dependent variable series.")
                if not all(isinstance(s, str) and s.lower() in valid_styles for s in point_style):
                    raise ValueError("Each point style must be one of: 'circle', 'square', 'diamond', 'triangle'.")
            elif isinstance(point_style, str):
                if point_style.lower() not in valid_styles:
                    raise ValueError("'point_style' must be one of: 'circle', 'square', 'diamond', 'triangle'.")
            else:
                raise ValueError("'point_style' must be a string or a list of strings.")
        if not isinstance(trendline, bool):
            raise ValueError("'trendline' must be a Boolean value.")
        if trend_colour is not None:
            if isinstance(trend_colour, list):
                if len(trend_colour) != num_series:
                    raise ValueError("If 'trend_colour' is a list, it must match the number of dependent variable series.")
                if not all(isinstance(c, str) for c in trend_colour):
                    raise ValueError("All entries in 'trend_colour' must be strings representing colours.")
            elif not isinstance(trend_colour, str):
                raise ValueError("'trend_colour' must be a string or a list of strings.")
        if not isinstance(legend, bool):
            raise ValueError("'legend' must be a Boolean value.")
        if point_labels is not None:
            if isinstance(point_labels, list):
                if len(point_labels) != num_series:
                    raise ValueError("If 'point_labels' is a list, it must match the number of dependent variable series.")
                if not all(isinstance(lbl, str) for lbl in point_labels):
                    raise ValueError("All entries in 'point_labels' must be strings.")
            elif not isinstance(point_labels, str):
                raise ValueError("'point_labels' must be a string or a list of strings.")
        if not isinstance(tooltip_threshold, int) or tooltip_threshold < 0:
            raise ValueError("'tooltip_threshold' must be a non-negative integer.")
        if not isinstance(margin, int) or margin < 0:
            raise ValueError("'margin' must be a non-negative integer.")
        if not isinstance(filename, str):
            raise ValueError("'filename' must be a string.")
        filename = self._normalize_html_filename(filename)
        if not isinstance(open_browser, bool):
            raise ValueError("'open_browser' must be a Boolean value.")
        
        # Normalize y_vars to a list of lists
        if isinstance(y_vars[0], (list, tuple)):
            series_list = y_vars
        else:
            series_list = [y_vars]

        num_series = len(series_list)

        # Strict enforcement: all series must match x_var length
        for idx, series in enumerate(series_list):
            if len(series) != len(x_var):
                raise ValueError(
                    f"Length mismatch: series {idx} has {len(series)} points, "
                    f"but x_var has {len(x_var)} points."
                )

        # Dimensions and ranges
        base_width, base_height = 800, 600

        xmin, xmax = min(x_var), max(x_var)
        ymin = min(min(series) for series in series_list)
        ymax = max(max(series) for series in series_list)

        if xmax == xmin: xmax = xmin + 1
        if ymax == ymin: ymax = ymin + 1

        # Estimate tick label width for dynamic Y-label offset
        tick_labels = [f"{ymin + i * (ymax - ymin) / num_ticks:.1f}" for i in range(num_ticks + 1)]
        max_label_len = max(len(lbl) for lbl in tick_labels)
        font_size = 12  # matches tick label font size
        est_label_width = max_label_len * font_size * 0.6
        y_label_offset = margin - est_label_width - 25  # 15 px padding

        # Reserve extra canvas space so label + legend are inside SVG
        extra_left = max(0, margin - y_label_offset)  # ensures leftward label fits
        extra_right = 180 if legend else 0            # ensures legend fits

        width = base_width + margin*2 + extra_left + extra_right
        height = base_height + margin*2

        # Plot area
        plot_left   = margin + extra_left
        plot_right  = width - margin - extra_right
        plot_top    = margin
        plot_bottom = height - margin

        # Scales
        xscale = (plot_right - plot_left) / (xmax - xmin)
        yscale = (plot_bottom - plot_top) / (ymax - ymin)

        sx = lambda x: plot_left + (x - xmin) * xscale
        sy = lambda y: plot_bottom - (y - ymin) * yscale

        # Style normalization
        def normalize_style(user_input, generator, label):
            if user_input is None:
                return [generator() for _ in range(num_series)]
            elif isinstance(user_input, str):
                return [user_input] * num_series
            elif isinstance(user_input, (list, tuple)):
                return [user_input[i % len(user_input)] for i in range(num_series)]
            else:
                raise ValueError(f"Invalid {label} input")

        def random_colour_palette(n_series):
            base_step = 360 / n_series
            offset = random.randint(0, 359)  # random starting hue
            return [
                f"hsl({int((offset + i * base_step) % 360)},70%,50%)"
                for i in range(n_series)
            ]

        def random_style():
            return random.choice(["circle", "square", "diamond", "triangle"])

        # Normalize colours and styles
        if point_colour is None:
            point_colours = random_colour_palette(num_series)
        else:
            point_colours = normalize_style(point_colour, None, "point_colour")

        point_styles = normalize_style(point_style, random_style, "point_style")

        if trend_colour is None:
            trend_colours = point_colours
        else:
            trend_colours = normalize_style(trend_colour, None, "trend_colour")


        # Normalize series labels
        if point_labels is None:
            point_labels = [f"Series {i+1}" for i in range(num_series)]
        elif isinstance(point_labels,str):
            point_labels = [point_labels]
        else:
            point_labels = [point_labels[i] if i < len(point_labels) else f"Series {i+1}"
                            for i in range(num_series)]

        # Begin SVG (fixed)
        buf = io.StringIO()
        buf.write(
            f'<svg xmlns="http://www.w3.org/2000/svg" '
            f'width="{width}" height="{height}" '
            f'viewBox="0 0 {width} {height}" '
            f'preserveAspectRatio="xMidYMid meet">\n'
        )
        buf.write('  <rect width="100%" height="100%" fill="white"/>\n')

        buf.write(f'  <title>{title}</title>\n')
        buf.write(f'  <desc>Scatterplot with {num_series} series.</desc>\n')

        # Definitions for point styles
        buf.write('  <defs>\n')
        for idx, (style, colour) in enumerate(zip(point_styles, point_colours)):
            if style == "circle":
                shape_def = f'<circle id="dot{idx}" r="{point_size}" fill="{colour}"/>'
            elif style == "square":
                half = point_size
                shape_def = f'<rect id="dot{idx}" x="-{half}" y="-{half}" width="{2*half}" height="{2*half}" fill="{colour}"/>'
            elif style == "diamond":
                s = point_size
                shape_def = f'<polygon id="dot{idx}" points="0,-{s} {s},0 0,{s} -{s},0" fill="{colour}"/>'
            elif style == "triangle":
                s = point_size
                shape_def = f'<polygon id="dot{idx}" points="0,-{s} {s},{s} -{s},{s}" fill="{colour}"/>'
            buf.write(f'    {shape_def}\n')
        buf.write('  </defs>\n')

        # Axes using plot bounds (not raw margin)
        buf.write(f'  <line x1="{plot_left}" y1="{plot_bottom}" x2="{plot_right}" y2="{plot_bottom}" stroke="black"/>\n')  # X axis
        buf.write(f'  <line x1="{plot_left}" y1="{plot_top}"    x2="{plot_left}"  y2="{plot_bottom}" stroke="black"/>\n')  # Y axis

        # Title and X label
        buf.write(f'  <text x="{(plot_left + plot_right)/2}" y="{height-15}" text-anchor="middle" font-size="16">{x_label}</text>\n')
        buf.write(f'  <text x="{width/2}" y="30" text-anchor="middle" font-size="20" font-weight="bold">{title}</text>\n')

        # Ticks and tick labels using plot area
        for i in range(num_ticks + 1):
            # X ticks
            tx = plot_left + i * (plot_right - plot_left) / num_ticks
            if x_is_date:
                valx = date_ticks[i]
            else:
                valx = xmin + i * (xmax - xmin) / num_ticks
            buf.write(f'  <line x1="{tx}" y1="{plot_bottom}" x2="{tx}" y2="{plot_bottom+5}" stroke="black"/>\n')
            buf.write(f'  <text x="{tx}" y="{plot_bottom+20}" text-anchor="middle" font-size="12">{valx:.1f}</text>\n')

            # Y ticks
            ty = plot_bottom - i * (plot_bottom - plot_top) / num_ticks
            valy = ymin + i * (ymax - ymin) / num_ticks
            buf.write(f'  <line x1="{plot_left}" y1="{ty}" x2="{plot_left-5}" y2="{ty}" stroke="black"/>\n')
            buf.write(f'  <text x="{plot_left-10}" y="{ty+4}" text-anchor="end" font-size="12">{valy:.1f}</text>\n')

        # Rotated Y-axis label: keep inside extra_left padding
        y_label_x = plot_left - (extra_left - 10)  # 10px inset from left padding
        y_label_y = (plot_top + plot_bottom) / 2
        buf.write(
            f'  <text x="{y_label_x}" y="{y_label_y}" text-anchor="middle" font-size="16" '
            f'transform="rotate(-90,{y_label_x},{y_label_y})">{y_label}</text>\n'
        )

        # Legend
        if legend:
            legend_font = 12
            swatch_size = 14
            swatch_gap = 10
            legend_row_gap = 6

            # Estimate text widths for labels (include "trend" if enabled)
            est_text_widths = []
            for lbl in point_labels:
                base_width = len(str(lbl)) * 7
                if trendline:
                    trend_width = len(str(lbl) + " trend") * 7
                    est_text_widths.append(max(base_width, trend_width))
                else:
                    est_text_widths.append(base_width)

            legend_inner_width = max(swatch_size + swatch_gap + tw for tw in est_text_widths)

            # Ensure the "Legend" title always fits
            min_title_width = len("Legend") * 8 + 20
            legend_width = max(legend_inner_width + 20, min_title_width)

            # Height accounts for series entries (and trendline rows if enabled)
            legend_height = len(point_labels) * (swatch_size + legend_row_gap) * (2 if trendline else 1) + 30

            legend_x = plot_right + 40
            legend_y = plot_top

            # Legend frame with rounded corners
            buf.write(
                f"<rect x='{legend_x}' y='{legend_y}' width='{legend_width}' height='{legend_height}' "
                f"fill='white' stroke='black' rx='6' ry='6'/>\n"
            )
            buf.write(
                f"<text x='{legend_x + 10}' y='{legend_y + 18}' font-size='14' text-anchor='start'>Legend</text>\n"
            )

            # Entries
            for idx, (style, colour, label) in enumerate(zip(point_styles, point_colours, point_labels)):
                entry_y = legend_y + 30 + legend_row_gap + idx * (swatch_size + legend_row_gap) * (2 if trendline else 1)

                # Draw symbol for series
                if style == "circle":
                    buf.write(f"<circle cx='{legend_x + 10}' cy='{entry_y}' r='{point_size}' fill='{colour}' stroke='black'/>\n")
                elif style == "square":
                    half = point_size
                    buf.write(f"<rect x='{legend_x + 10 - half}' y='{entry_y - half}' width='{2*half}' height='{2*half}' fill='{colour}' stroke='black'/>\n")
                elif style == "diamond":
                    s = point_size
                    buf.write(f"<polygon points='{legend_x+10},{entry_y-s} {legend_x+10+s},{entry_y} {legend_x+10},{entry_y+s} {legend_x+10-s},{entry_y}' fill='{colour}' stroke='black'/>\n")
                elif style == "triangle":
                    s = point_size
                    buf.write(f"<polygon points='{legend_x+10},{entry_y-s} {legend_x+10+s},{entry_y+s} {legend_x+10-s},{entry_y+s}' fill='{colour}' stroke='black'/>\n")

                buf.write(f"<text x='{legend_x + 10 + swatch_size + swatch_gap}' y='{entry_y+4}' font-size='{legend_font}' text-anchor='start'>{label}</text>\n")

                # Trend line entry
                if trendline:
                    y_trend = entry_y + swatch_size + legend_row_gap
                    buf.write(f"<line x1='{legend_x + 5}' y1='{y_trend}' x2='{legend_x + 25}' y2='{y_trend}' stroke='{trend_colours[idx]}' stroke-width='2'/>\n")
                    buf.write(f"<text x='{legend_x + 10 + swatch_size + swatch_gap}' y='{y_trend+4}' font-size='{legend_font}' text-anchor='start'>{label} trend</text>\n")

            buf.write('  </g>\n')

        # Series points (use sx/sy consistently)
        for idx, series in enumerate(series_list):
            buf.write(f'  <g id="series{idx}">\n')

            include_tooltips = len(series) <= tooltip_threshold
            style = point_styles[idx]
            colour = point_colours[idx]

            if include_tooltips:
                for x, y in zip(x_var, series):
                    cx, cy = sx(x), sy(y)
                    if style == "circle":
                        buf.write(f'    <circle cx="{cx}" cy="{cy}" r="{point_size}" fill="{colour}"><title>({x:.2f},{y:.2f})</title></circle>\n')
                    elif style == "square":
                        half = point_size
                        buf.write(f'    <rect x="{cx-half}" y="{cy-half}" width="{2*half}" height="{2*half}" fill="{colour}"><title>({x:.2f},{y:.2f})</title></rect>\n')
                    elif style == "diamond":
                        s = point_size
                        buf.write(f'    <polygon points="{cx},{cy-s} {cx+s},{cy} {cx},{cy+s} {cx-s},{cy}" fill="{colour}"><title>({x:.2f},{y:.2f})</title></polygon>\n')
                    elif style == "triangle":
                        s = point_size
                        buf.write(f'    <polygon points="{cx},{cy-s} {cx+s},{cy+s} {cx-s},{cy+s}" fill="{colour}"><title>({x:.2f},{y:.2f})</title></polygon>\n')
            else:
                # Compact <use> references (no tooltips)
                point_lines = "".join(
                    f'    <use href="#dot{idx}" x="{sx(x)}" y="{sy(y)}"/>\n'
                    for x, y in zip(x_var, series)
                )
                buf.write(point_lines)

            buf.write('  </g>\n')

            # Trend line with tooltip (use sx/sy and plot bounds)
            if trendline:
                n = len(x_var)
                sum_x = sum(x_var)
                sum_y = sum(series)
                sum_xy = sum(x * y for x, y in zip(x_var, series))
                sum_x2 = sum(x * x for x in x_var)

                denom = (n * sum_x2 - sum_x ** 2)
                slope = (n * sum_xy - sum_x * sum_y) / denom if denom != 0 else 0.0
                intercept = (sum_y - slope * sum_x) / n

                x1_data, y1_data = xmin, slope * xmin + intercept
                x2_data, y2_data = xmax, slope * xmax + intercept

                def clip_to_y(xd, yd):
                    if yd < ymin:
                        xd = (ymin - intercept) / slope if slope != 0 else xd
                        yd = ymin
                    elif yd > ymax:
                        xd = (ymax - intercept) / slope if slope != 0 else xd
                        yd = ymax
                    return xd, yd

                x1_data, y1_data = clip_to_y(x1_data, y1_data)
                x2_data, y2_data = clip_to_y(x2_data, y2_data)

                x1_data = max(min(x1_data, xmax), xmin)
                x2_data = max(min(x2_data, xmax), xmin)

                x1 = sx(x1_data)
                y1 = sy(y1_data)
                x2 = sx(x2_data)
                y2 = sy(y2_data)

                buf.write(
                    f'  <line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" '
                    f'stroke="{trend_colours[idx]}" stroke-width="2">'
                    f'<title>y = {slope:.3f}x + {intercept:.3f}</title></line>\n'
                )
        # End SVG
        buf.write('</svg>\n')

        # Also write HTML wrapper with save button
        html_filename = filename
        html_content = f"""<!DOCTYPE html>
        <html>
        <head>
        <meta charset="utf-8">
        <title>{title}</title>
        <style>
            html, body {{
            height: 100%;
            margin: 0;
            }}
            .wrap {{
            width: 100vw;
            height: 100vh;
            display: flex;
            justify-content: center;
            align-items: center;
            }}
            svg {{
            max-width: 100vw;
            max-height: 100vh;
            width: 100%;
            height: auto;
            display: block;
            background: white;
            font-family: Arial, Helvetica, sans-serif;
            }}
            #saveBtn {{
            position: fixed;
            top: 10px;
            right: 10px;
            padding: 6px 12px;
            font-size: 14px;
            cursor: pointer;
            }}
        </style>
        </head>
        <body>
        <div class="wrap">
            {buf.getvalue()}
        </div>
        <button id="saveBtn" onclick="downloadPNG()">Save as PNG</button>
        <script>
            function downloadPNG() {{
            const svg = document.querySelector("svg");
            const serializer = new XMLSerializer();
            const svgStr = serializer.serializeToString(svg);

            // Use full viewBox dimensions if present
            let width, height;
            if (svg.viewBox && svg.viewBox.baseVal) {{
                width = svg.viewBox.baseVal.width;
                height = svg.viewBox.baseVal.height;
            }} else {{
                width = svg.width.baseVal.value;
                height = svg.height.baseVal.value;
            }}

            const canvas = document.createElement("canvas");
            canvas.width = width;
            canvas.height = height;
            const ctx = canvas.getContext("2d");

            const img = new Image();
            img.onload = function() {{
                ctx.drawImage(img, 0, 0, width, height);
                const link = document.createElement("a");
                // Use plot title instead of file path
                const safeTitle = "{title}".replace(/[^a-z0-9]+/gi, "_").toLowerCase();
                link.download = safeTitle + ".png";
                link.href = canvas.toDataURL("image/png");
                link.click();
            }};
            img.src = "data:image/svg+xml;base64," + btoa(unescape(encodeURIComponent(svgStr)));
            }}
        </script>
        </body>
        </html>"""

        # Write file
        with open(html_filename, "w") as f:
            f.write(html_content)

        # Open in browser
        if open_browser:
            import webbrowser
            webbrowser.open(html_filename)

    def line_plot(self,x_var, y_vars,title="Line Plot",x_label="Independent Variable", y_label="Dependent Variable",num_ticks=5,line_weight=2,line_colours=None,trendline=False,trend_colours=None,legend=False,line_labels=None,margin=60,filename="line_plot.html",open_browser=False):
        """Create a line plot for a single independent variable ('x_var') and one or more dependent variables ('y_vars')  and configure plot elements.

        Parameters:

        x_var (list): the independent variable to be visualized. May be the key of a cached statistic or a date interval. To pass a date interval, use the string "date:interval". Possible intervals include "date:days", "date:months", and "date:years".

        y_vars (string, list): the dependent variable(s) to be visualized. May be a key of a cached statistic, or a list of statistic keys. Each series must match the length of x_var.

        title (string): the title of the line plot.  

        x_label (string): the label of the x axis.

        y_label (string): the label of the y axis.  

        num_ticks (integer): the number of tick marks to draw on each axis.

        line_weight (integer): the stroke width of the lines on the plot (in pixels).

        line_colours (string, list): if a single dependent variable is given, this should be a single string representing the colour of the line. If multiple dependent variables are given, this should be a list of strings corresponding to the colour of each variable. If no colours are specified or the number of specified colours does not equal the number of dependent variables, random colours will be generated. Colours may be specified as a common colour name or hex code.

        trendline (Boolean): flag to indicate if trend lines for each dependent variable will be calculated and displayed.

        trend_colours (string, list): if a single dependent variable is given, this should be a single string representing the colour of the trend line. If multiple dependent variables are given, this should be a list of strings corresponding to the colour of each trend line. If no colours are specified or the number of specified colours does not equal the number of dependent variables, random colours will be generated. Colours may be specified as a common colour name or hex code.
        
        legend (Boolean): flag to indicate if a legend will be displayed.

        line_labels (string, list): the labels of each dependent variable series. If no labels are given, generic labels ("Series 1", "Series 2", ...) will be generated. A legend must be created to view series labels.
        
        margin (integer): the margin size (in pixels) around the plot area.  
        
        filename (string): the name of the output file. Include the output file path in the string or prepend sc.get_out_dir() to the filename.

        open_browser (Boolean): flag to indicate if the generated file should be automatically opened in the default web browser."""
        x_is_date = False
        if "date:" in x_var:
            if not self._dates:
                raise ValueError("ClimateDataset has no dates.")
            if not x_var in ["date:days","date:months","date:years"]:
                raise ValueError("Date interval must be one of: date:days, date:months, date:years.")
            if x_var == "date:days":
                dates = self.get_dates("Days")
            if x_var == "date:months":
                dates = self.get_dates("Months")
            if x_var == "date:years":
                dates = self.get_dates("Years")
            x_var = [i for i in range(len(dates))]
            date_ticks = [dates[i] for i in self._compute_categorical_ticks(len(dates),num_ticks)]
            x_is_date = True
        else:
            x_var = self.get_stat(x_var)
        
        if isinstance(y_vars,str):
            y_vars = [y_vars]
        
        y_vars = [self.get_stat(var) for var in y_vars]
        if len(y_vars) == 1:
            y_vars = y_vars[0]
        
        is_flat = all(isinstance(v, (int, float)) for v in y_vars)
        is_nested = all(isinstance(v, list) for v in y_vars)
        if not is_flat and not is_nested:
            raise ValueError("'y_vars' must be a list of numeric values or a list of lists of numeric values.")
        if is_flat:
            if len(y_vars) != len(x_var):
                raise ValueError("The dependent variable series in 'y_vars' must match the length of 'x_var'.")
            num_series = 1
        else:
            if any(len(series) != len(x_var) for series in y_vars):
                raise ValueError("Each dependent variable series in 'y_vars' must match the length of 'x_var'.")
            for series in y_vars:
                if not all(isinstance(v, (int, float)) for v in series):
                    raise ValueError("All values in each dependent variable series must be numeric (int or float).")
            num_series = len(y_vars)
        if not isinstance(title, str):
            raise ValueError("'title' must be a string.")
        if not isinstance(x_label, str):
            raise ValueError("'x_label' must be a string.")
        if not isinstance(y_label, str):
            raise ValueError("'y_label' must be a string.")
        if not isinstance(num_ticks, int) or num_ticks <= 0:
            raise ValueError("'num_ticks' must be a positive integer.")
        if not isinstance(line_weight, int) or line_weight <= 0:
            raise ValueError("'line_weight' must be a positive integer.")
        if line_colours is not None:
            if isinstance(line_colours, list):
                if len(line_colours) != num_series:
                    raise ValueError("If 'line_colours' is a list, it must match the number of dependent variable series.")
                if not all(isinstance(c, str) for c in line_colours):
                    raise ValueError("All entries in 'line_colours' must be strings representing colours.")
            elif not isinstance(line_colours, str):
                raise ValueError("'line_colours' must be a string or a list of strings.")
        if not isinstance(trendline, bool):
            raise ValueError("'trendline' must be a Boolean value.")
        if trend_colours is not None:
            if isinstance(trend_colours, list):
                if len(trend_colours) != num_series:
                    raise ValueError("If 'trend_colours' is a list, it must match the number of dependent variable series.")
                if not all(isinstance(c, str) for c in trend_colours):
                    raise ValueError("All entries in 'trend_colours' must be strings representing colours.")
            elif not isinstance(trend_colours, str):
                raise ValueError("'trend_colours' must be a string or a list of strings.")
        if not isinstance(legend, bool):
            raise ValueError("'legend' must be a Boolean value.")
        if line_labels is not None:
            if not isinstance(line_labels, (str, list)):
                raise ValueError("'line_labels' must be a string or a list of strings.")
            if len(line_labels) != num_series and not isinstance(line_labels,str):
                raise ValueError("Length of 'line_labels' must match the number of dependent variable series.")
            if not all(isinstance(lbl, str) for lbl in line_labels):
                raise ValueError("All entries in 'line_labels' must be strings.")
        if not isinstance(margin, int) or margin < 0:
            raise ValueError("'margin' must be a non-negative integer.")
        if not isinstance(filename, str):
            raise ValueError("'filename' must be a string.")
        filename = self._normalize_html_filename(filename)
        if not isinstance(open_browser, bool):
            raise ValueError("'open_browser' must be a Boolean value.")
        
        order = sorted(range(len(x_var)), key=lambda i: x_var[i])
        x_var = [x_var[i] for i in order]
        
        if is_flat:
            y_vars = [y_vars[i] for i in order]
        else:
            y_vars = [
                [series[i] for i in order]
                for series in y_vars
            ]
        
        # Normalize y_vars to list of series
        if not isinstance(y_vars[0], (list, tuple)):
            series_list = [y_vars]
        else:
            series_list = y_vars
        num_series = len(series_list)

        # Normalize colours
        if line_colours is None:
            base_step = 360 / num_series
            offset = random.randint(0, 359)  # random starting hue
            line_colours = [
                f"hsl({int((offset + i * base_step) % 360)},70%,40%)"
                for i in range(num_series)
            ]

        # Match trend colours to line colours unless user supplied
        if trend_colours is None:
            trend_colours = line_colours

        if line_labels is None:
            line_labels = [f"Series {i+1}" for i in range(num_series)]
        elif isinstance(line_labels,str):
            line_labels = [line_labels]

        # Data ranges
        xmin, xmax = min(x_var), max(x_var)
        ymin = min(min(series) for series in series_list)
        ymax = max(max(series) for series in series_list)

        # Estimate tick label width for dynamic Y-label offset
        tick_labels = [f"{round(ymin + i * (ymax - ymin) / num_ticks, 2)}" for i in range(num_ticks + 1)]
        max_label_len = max(len(lbl) for lbl in tick_labels)
        font_size = 12  # matches tick label font size
        est_label_width = max_label_len * font_size * 0.6
        y_label_offset = margin - est_label_width - 15  # 15 px padding

        # Reserve extra canvas space so label fits
        extra_left = max(0, margin - y_label_offset)
        extra_left = est_label_width + 50
        extra_right = margin + (100 if legend else 0)
        extra_top = margin + 40
        extra_bottom = margin + 40

        width = 800 + extra_left + extra_right
        height = 600 + extra_top + extra_bottom

        plot_left = margin + extra_left
        plot_right = width - extra_right
        plot_top = extra_top
        plot_bottom = height - extra_bottom


        # Coordinate transforms
        def sx(x): return plot_left + (x - xmin) / (xmax - xmin) * (plot_right - plot_left)
        def sy(y): return plot_bottom - (y - ymin) / (ymax - ymin) * (plot_bottom - plot_top)

        # Begin SVG output
        buffer = io.StringIO()
        buffer.write(f"<svg xmlns='http://www.w3.org/2000/svg' width='{width}' height='{height}' "
                    f"viewBox='0 0 {width} {height}' style='font-family:sans-serif'>\n")
        
        buffer.write('  <rect width="100%" height="100%" fill="white"/>\n')

        # Title and description for accessibility
        buffer.write(f"<title>{title}</title>\n")
        buffer.write(f"<desc>Responsive line plot with {num_series} series</desc>\n")

        # Axes
        buffer.write(f"<line x1='{plot_left}' y1='{plot_top}' x2='{plot_left}' y2='{plot_bottom}' "
                    f"stroke='black'/>\n")
        buffer.write(f"<line x1='{plot_left}' y1='{plot_bottom}' x2='{plot_right}' y2='{plot_bottom}' "
                    f"stroke='black'/>\n")

        # Axis labels
        y_label_x = (plot_left - 10) - est_label_width  - 20 # 10px inset from left padding
        y_label_y = (plot_top + plot_bottom) / 2

        buffer.write(f"<text x='{(plot_left+plot_right)/2}' y='{height - margin}' "
                    f"text-anchor='middle'>{x_label}</text>\n")
        buffer.write(f"<text x='{y_label_x}' y='{y_label_y}' text-anchor='middle' "
                f"transform='rotate(-90 {y_label_x},{y_label_y})'>{y_label}</text>\n")

        # Title
        buffer.write(f"<text x='{(plot_left+plot_right)/2}' y='{margin}' "
                    f"text-anchor='middle' font-size='16'>{title}</text>\n")

        # Ticks and tick labels
        for i in range(num_ticks+1):
            # X ticks
            xt = xmin + i*(xmax-xmin)/num_ticks
            x_pos = sx(xt)
            if x_is_date:
                xt = date_ticks[i]
            buffer.write(f"<line x1='{x_pos}' y1='{plot_bottom}' x2='{x_pos}' y2='{plot_bottom+5}' stroke='black'/>\n")
            buffer.write(f"<text x='{x_pos}' y='{plot_bottom+20}' text-anchor='middle'>{round(xt,2)}</text>\n")

            # Y ticks
            yt = ymin + i*(ymax-ymin)/num_ticks
            y_pos = sy(yt)
            buffer.write(f"<line x1='{plot_left-5}' y1='{y_pos}' x2='{plot_left}' y2='{y_pos}' stroke='black'/>\n")
            buffer.write(f"<text x='{plot_left-10}' y='{y_pos+4}' text-anchor='end'>{round(yt,2)}</text>\n")

        #Legend
        if legend:
            legend_font = 12
            swatch_size = 20   # length of line segment
            swatch_gap = 10
            legend_row_gap = 6

            # Estimate text widths for labels (include "trend" if needed)
            est_text_widths = []
            for lbl in line_labels:
                base_width = len(str(lbl)) * 7
                trend_width = len(str(lbl) + " trend") * 7 if trendline else base_width
                est_text_widths.append(max(base_width, trend_width))

            legend_inner_width = max(swatch_size + swatch_gap + tw for tw in est_text_widths)

            # Ensure the "Legend" title always fits
            min_title_width = len("Legend") * 8 + 20
            legend_width = max(legend_inner_width + 20, min_title_width)

            # Height accounts for series entries (two rows per series if trend lines are shown)
            legend_height = len(line_labels) * (swatch_size + legend_row_gap) * (2 if trendline else 1) + 30

            legend_x = plot_right + 40
            legend_y = plot_top

            # Legend frame with rounded corners
            buffer.write(
                f"<rect x='{legend_x}' y='{legend_y}' width='{legend_width}' height='{legend_height}' "
                f"fill='white' stroke='black' rx='6' ry='6'/>\n"
            )
            buffer.write(
                f"<text x='{legend_x + 10}' y='{legend_y + 18}' font-size='14' text-anchor='start'>Legend</text>\n"
            )

            # Entries
            for i, label in enumerate(line_labels):
                entry_y = legend_y + 30 + legend_row_gap + i * (swatch_size + legend_row_gap) * (2 if trendline else 1)

                # Draw line swatch
                buffer.write(
                    f"<line x1='{legend_x + 10}' y1='{entry_y}' x2='{legend_x + 10 + swatch_size}' y2='{entry_y}' "
                    f"stroke='{line_colours[i]}' stroke-width='{line_weight}'/>\n"
                )
                buffer.write(
                    f"<text x='{legend_x + 10 + swatch_size + swatch_gap}' y='{entry_y+4}' "
                    f"font-size='{legend_font}' text-anchor='start'>{label}</text>\n"
                )

                # Trend line entry (second row)
                if trendline:
                    y_trend = entry_y + swatch_size + legend_row_gap
                    buffer.write(
                        f"<line x1='{legend_x + 10}' y1='{y_trend}' x2='{legend_x + 10 + swatch_size}' y2='{y_trend}' "
                        f"stroke='{trend_colours[i]}' stroke-dasharray='4' stroke-width='1'/>\n"
                    )
                    buffer.write(
                        f"<text x='{legend_x + 10 + swatch_size + swatch_gap}' y='{y_trend+4}' "
                        f"font-size='{legend_font}' text-anchor='start'>{label} trend</text>\n"
        )
        
        # Draw series lines and tooltips
        for i, series in enumerate(series_list):
            colour = line_colours[i]

            # Build path string for the line
            path_d = "M " + " ".join(f"{sx(x_var[j])},{sy(series[j])}" for j in range(len(x_var)))
            buffer.write(f"<path d='{path_d}' fill='none' stroke='{colour}' stroke-width='{line_weight}'/>\n")

            # Add minimal markers at start and end points with tooltips
            if len(series) > 0:
                # Start point
                x_start, y_start = sx(x_var[0]), sy(series[0])
                buffer.write(f"<circle cx='{x_start}' cy='{y_start}' r='1' fill='transparent' stroke='none'>"
                            f"<title>{line_labels[i]} start: ({x_var[0]}, {series[0]})</title></circle>\n")

                # End point
                x_end, y_end = sx(x_var[-1]), sy(series[-1])
                buffer.write(f"<circle cx='{x_end}' cy='{y_end}' r='1' fill='transparent' stroke='none'>"
                            f"<title>{line_labels[i]} end: ({x_var[-1]}, {series[-1]})</title></circle>\n")

            # Optional trendline
            if trendline:
                n = len(x_var)
                x_mean = sum(x_var)/n
                y_mean = sum(series)/n
                num = sum((x_var[j]-x_mean)*(series[j]-y_mean) for j in range(n))
                den = sum((x_var[j]-x_mean)**2 for j in range(n))
                slope = num/den if den != 0 else 0
                intercept = y_mean - slope*x_mean

                y_start = slope*xmin + intercept
                y_end = slope*xmax + intercept
                buffer.write(f"<line x1='{sx(xmin)}' y1='{sy(y_start)}' "
                            f"x2='{sx(xmax)}' y2='{sy(y_end)}' "
                            f"stroke='{trend_colours[i]}' stroke-dasharray='4' stroke-width='1'/>\n")

        # Close SVG
        buffer.write("</svg>\n")

        # Also write HTML wrapper with save button
        html_filename = filename
        html_content = f"""<!DOCTYPE html>
        <html>
        <head>
        <meta charset="utf-8">
        <title>{title}</title>
        <style>
            html, body {{
                height: 100%;
                margin: 0;
            }}
            .wrap {{
                width: 100vw;
                height: 100vh;
                display: flex;
                justify-content: center;
                align-items: center;
            }}
            svg {{
                max-width: 100vw;
                max-height: 100vh;
                width: 100%;
                height: auto;
                display: block;
                background: white;
                font-family: Arial, Helvetica, sans-serif;
            }}
            #saveBtn {{
                position: fixed;
                top: 10px;
                right: 10px;
                padding: 6px 12px;
                font-size: 14px;
                cursor: pointer;
            }}
        </style>
        </head>
        <body>
        <div class="wrap">
            {buffer.getvalue()}
        </div>
        <button id="saveBtn" onclick="downloadPNG()">Save as PNG</button>
        <script>
        function downloadPNG() {{
            const svg = document.querySelector("svg");
            const serializer = new XMLSerializer();
            const svgStr = serializer.serializeToString(svg);

            let width, height;
            if (svg.viewBox && svg.viewBox.baseVal) {{
                width = svg.viewBox.baseVal.width;
                height = svg.viewBox.baseVal.height;
            }} else {{
                width = svg.width.baseVal.value;
                height = svg.height.baseVal.value;
            }}

            const canvas = document.createElement("canvas");
            canvas.width = width;
            canvas.height = height;
            const ctx = canvas.getContext("2d");

            const img = new Image();
            img.onload = function() {{
                ctx.drawImage(img, 0, 0, width, height);
                const link = document.createElement("a");
                const safeTitle = "{title}".replace(/[^a-z0-9]+/gi, "_").toLowerCase();
                link.download = safeTitle + ".png";
                link.href = canvas.toDataURL("image/png");
                link.click();
            }};
            img.src = "data:image/svg+xml;base64," + btoa(unescape(encodeURIComponent(svgStr)));
        }}
        </script>
        </body>
        </html>"""

        with open(html_filename, "w", encoding="utf-8") as f:
            f.write(html_content)

        # Optionally open in browser (open HTML wrapper so button is visible)
        if open_browser:
            import webbrowser
            webbrowser.open(html_filename)

    def histogram(self,stat,title="Histogram",x_label="Value",y_label="Frequency",num_bins=None,bar_colour=None,margin=60,filename="histogram.html",open_browser=False):
        """Create a histogram for a single cached statistic ('stat') and configure plot elements.

        Parameters:

        stat (string): the name of a cached statistic in this ClimateDataset to visualize.

        title (string): the title of the histogram.

        x_label (string): the label of the x axis.

        y_label (string): the label of the y axis.

        num_bins (integer, optional): the number of bins to divide the data into. If not specified, the optimal number of bins is calculated using Sturge's Formula.

        bar_colour (string, optional): the colour of the bars. If not specified, a random colour will be generated. Colours may be specified as a common colour name or hex code.

        margin (integer): the margin size (in pixels) around the plot area.

        filename (string): the name of the output file. Include the output file path in the string or prepend sc.get_out_dir() to the filename.

        open_browser (Boolean): flag to indicate if the generated file should be automatically opened in the default web browser."""
        variable = self.get_stat(stat)
        
        if not isinstance(title, str):
            raise ValueError("'title' must be a string.")
        if not isinstance(x_label, str):
            raise ValueError("'x_label' must be a string.")
        if not isinstance(y_label, str):
            raise ValueError("'y_label' must be a string.")
        if num_bins is not None:
            if not isinstance(num_bins, int) or num_bins <= 0:
                raise ValueError("'num_bins' must be a positive integer.")
        if bar_colour is not None and not isinstance(bar_colour, str):
            raise ValueError("'bar_colour' must be a string representing a colour.")
        if not isinstance(margin, int) or margin < 0:
            raise ValueError("'margin' must be a non-negative integer.")
        if not isinstance(filename, str):
            raise ValueError("'filename' must be a string.")
        filename = self._normalize_html_filename(filename)
        if not isinstance(open_browser, bool):
            raise ValueError("'open_browser' must be a Boolean value.")
        
        n = len(variable)
        data_min, data_max = min(variable), max(variable)

        # Calculate bins
        if num_bins is None:
            if n > 30:
                bins = math.ceil(math.log2(n)) + 1  # Sturges' formula
            else:
                bins = len(set(variable))
        else:
            bins = num_bins

        if bins < 2:
            bins = 2
        elif bins > 20:
            bins = 20
        
        num_bins = bins

        # Now use bins to compute bin_edges and counts
        bin_edges = [data_min + i*(data_max-data_min)/bins for i in range(bins+1)]
        counts = [0]*bins
        for value in variable:
            # find bin index
            idx = min(int((value-data_min)/(data_max-data_min)*bins), bins-1)
            counts[idx] += 1

        # Normalize bar colour
        if bar_colour is None:
            hue = random.randint(0, 360)
            bar_colour = f"hsl({hue},70%,50%)"
        
        # Define plot dimensions
        plot_width = 600
        plot_height = 400

        # Define canvas dimensions (plot size + margins)
        canvas_width = 800 + 2*margin
        canvas_height = 600 + 2*margin

        # Begin SVG output
        buf = io.StringIO()
        buf.write(f"<svg xmlns='http://www.w3.org/2000/svg' width='{canvas_width}' height='{canvas_height}' "
                f"viewBox='0 0 {canvas_width} {canvas_height}' style='font-family:sans-serif'>\n")

        # White background rectangle
        buf.write("  <rect width='100%' height='100%' fill='white'/>\n")

        # Title and description for accessibility
        buf.write(f"<title>{title}</title>\n")
        buf.write(f"<desc>Responsive histogram with {num_bins} bins</desc>\n")

        # Plot area (centered)
        plot_left = (canvas_width - plot_width) / 2
        plot_right = plot_left + plot_width
        plot_top = (canvas_height - plot_height) / 2
        plot_bottom = plot_top + plot_height

        # Axes
        buf.write(f"<line x1='{plot_left}' y1='{plot_top}' x2='{plot_left}' y2='{plot_bottom}' stroke='black'/>\n")
        buf.write(f"<line x1='{plot_left}' y1='{plot_bottom}' x2='{plot_right}' y2='{plot_bottom}' stroke='black'/>\n")

        # Title
        buf.write(f"<text x='{(plot_left+plot_right)/2}' y='{plot_top-20}' text-anchor='middle' font-size='16'>{title}</text>\n")

        # Determine max count for scaling
        max_count = max(counts)

        # Coordinate transforms
        def sx(x): return plot_left + (x - data_min) / (data_max - data_min) * (plot_right - plot_left)
        def sy(y): return plot_bottom - (y / max_count) * (plot_bottom - plot_top)

        # Ticks and tick labels
        for i in range(num_bins+1):
            x_pos = sx(bin_edges[i])
            buf.write(f"<line x1='{x_pos}' y1='{plot_bottom}' x2='{x_pos}' y2='{plot_bottom+5}' stroke='black'/>\n")
            buf.write(f"<text x='{x_pos}' y='{plot_bottom+20}' transform='rotate(-45 {x_pos},{plot_bottom+20})' "
                    f"text-anchor='end'>{round(bin_edges[i],2)}</text>\n")

        for j in range(5+1):
            y_val = j*max_count/5
            y_pos = sy(y_val)
            buf.write(f"<line x1='{plot_left-5}' y1='{y_pos}' x2='{plot_left}' y2='{y_pos}' stroke='black'/>\n")
            buf.write(f"<text x='{plot_left-10}' y='{y_pos+4}' text-anchor='end'>{int(y_val)}</text>\n")
        
        # Draw bars
        for i in range(num_bins):
            x0 = sx(bin_edges[i])
            x1 = sx(bin_edges[i+1])
            bar_width = x1 - x0
            y0 = sy(counts[i])
            y1 = plot_bottom
            buf.write(f"<rect x='{x0}' y='{y0}' width='{bar_width}' height='{y1-y0}' "
                    f"fill='{bar_colour}' stroke='black'>\n")
            buf.write(f"<title>Bin {i+1}: {round(bin_edges[i],2)}–{round(bin_edges[i+1],2)}, Count={counts[i]}</title>\n")
            buf.write("</rect>\n")
        
        # Dynamic offset for x-axis label
        max_label_len = max(len(str(round(edge,2))) for edge in bin_edges)
        base_offset = 40
        x_label_offset = base_offset + max_label_len * 5

        # Find longest y tick label
        max_y_label_len = max(len(str(int(j*max_count/5))) for j in range(6))

        # Base offset for small labels
        base_offset = 30

        # Add extra spacing proportional to label length
        y_label_offset = base_offset + max_y_label_len * 6   # tweak multiplier for font size

        # Axis labels (moved here, after ticks)
        buf.write(f"<text x='{(plot_left+plot_right)/2}' y='{plot_bottom+x_label_offset}' "
                f"text-anchor='middle'>{x_label}</text>\n")

        buf.write(f"<text x='{plot_left-y_label_offset}' y='{(plot_top+plot_bottom)/2}' text-anchor='middle' "
            f"transform='rotate(-90 {plot_left-y_label_offset},{(plot_top+plot_bottom)/2})'>{y_label}</text>\n")

        # Close SVG
        buf.write("</svg>\n")

        # Also write HTML wrapper with save button
        html_filename = filename
        html_content = f"""<!DOCTYPE html>
        <html>
        <head>
        <meta charset="utf-8">
        <title>{title}</title>
        <style>
            html, body {{
                height: 100%;
                margin: 0;
            }}
            .wrap {{
                width: 100vw;
                height: 100vh;
                display: flex;
                justify-content: center;
                align-items: center;
            }}
            svg {{
                max-width: 100vw;
                max-height: 100vh;
                width: 100%;
                height: auto;
                display: block;
                background: white;
                font-family: Arial, Helvetica, sans-serif;
            }}
            #saveBtn {{
                position: fixed;
                top: 10px;
                right: 10px;
                padding: 6px 12px;
                font-size: 14px;
                cursor: pointer;
            }}
        </style>
        </head>
        <body>
        <div class="wrap">
            {buf.getvalue()}
        </div>
        <button id="saveBtn" onclick="downloadPNG()">Save as PNG</button>
        <script>
        function downloadPNG() {{
            const svg = document.querySelector("svg");
            const serializer = new XMLSerializer();
            const svgStr = serializer.serializeToString(svg);

            let width, height;
            if (svg.viewBox && svg.viewBox.baseVal) {{
                width = svg.viewBox.baseVal.width;
                height = svg.viewBox.baseVal.height;
            }} else {{
                width = svg.width.baseVal.value;
                height = svg.height.baseVal.value;
            }}

            const canvas = document.createElement("canvas");
            canvas.width = width;
            canvas.height = height;
            const ctx = canvas.getContext("2d");

            const img = new Image();
            img.onload = function() {{
                ctx.drawImage(img, 0, 0, width, height);
                const link = document.createElement("a");
                const safeTitle = "{title}".replace(/[^a-z0-9]+/gi, "_").toLowerCase();
                link.download = safeTitle + ".png";
                link.href = canvas.toDataURL("image/png");
                link.click();
            }};
            img.src = "data:image/svg+xml;base64," + btoa(unescape(encodeURIComponent(svgStr)));
        }}
        </script>
        </body>
        </html>"""

        with open(html_filename, "w", encoding="utf-8") as f:
            f.write(html_content)

        # Optionally open in browser (open HTML wrapper so button is visible)
        if open_browser:
            import webbrowser
            webbrowser.open(html_filename)

    def box_plot(self,stats,labels=None,title="Box Plot",x_label="Categories",y_label="Values",num_ticks=5,colour="#4e79a7",margin=60,filename="box_plot.html",open_browser=False):
        """Create a box plot from a list of cached statistics ('stats') and configure plot elements. One box will be created per series.

        Parameters:

        stats (string, list): the name of a cached statistic or the list of cached statistics in this ClimateDataset to visualize.

        labels (list): the list of category labels for the x axis. Must be the same length as data.

        title (string): the title of the box plot.

        x_label (string): the label of the x axis.

        y_label (string): the label of the y axis.

        num_ticks (integer): the number of tick marks to draw on the y axis.

        colour (string): the colour of the boxes. If not specified, a random colour will be generated. Colours may be specified as a common colour name or hex code.

        margin (integer): the margin size (in pixels) around the plot area.

        filename (string): the name of the output  file. Include the output file path in the string or prepend sc.get_out_dir() to the filename.

        open_browser (Boolean): flag to indicate if the generated file should be automatically opened in the default web browser."""
        if isinstance(stats,str):
            stats = [stats]
        
        data = [self.get_stat(stat) for stat in stats]
        num_series = len(data)
        if labels is not None:
            if not isinstance(labels, list) or len(labels) != num_series:
                raise ValueError("'labels' must be a list with one label per data series.")
            if not all(isinstance(lbl, str) for lbl in labels):
                raise ValueError("All entries in 'labels' must be strings.")
        if not isinstance(title, str):
            raise ValueError("'title' must be a string.")
        if not isinstance(x_label, str):
            raise ValueError("'x_label' must be a string.")
        if not isinstance(y_label, str):
            raise ValueError("'y_label' must be a string.")
        if not isinstance(num_ticks, int) or num_ticks <= 0:
            raise ValueError("'num_ticks' must be a positive integer.")
        if colour is not None and not isinstance(colour, str):
            raise ValueError("'colour' must be a string representing a colour.")
        if not isinstance(margin, int) or margin < 0:
            raise ValueError("'margin' must be a non-negative integer.")
        if not isinstance(filename, str):
            raise ValueError("'filename' must be a string.")
        filename = self._normalize_html_filename(filename)
        if not isinstance(open_browser, bool):
            raise ValueError("'open_browser' must be a Boolean value.")

        if labels is None:
            labels = [f"Category {i+1}" for i in range(len(data))]
        else:
            labels = [str(lbl) for lbl in labels]  # ensure string labels

        n_cat = len(data)

        # Dynamic margins (same pattern as bar chart)
        extra_left = margin + 40   # space for y-axis labels
        extra_right = margin
        extra_top = margin + 40    # space for title
        extra_bottom = margin + 60 # space for x-axis labels

        width = 800 + extra_left + extra_right
        height = 600 + extra_top + extra_bottom

        plot_left = extra_left
        plot_right = width - extra_right
        plot_top = extra_top
        plot_bottom = height - extra_bottom

        # Axis ranges
        all_values = [v for series in data for v in series]
        y_min = min(all_values)
        y_max = max(all_values)

        # Slot width: total plot width divided by number of categories
        slot_width = (plot_right - plot_left) / n_cat

        # Optimal box width: leave some spacing between boxes
        box_width = slot_width * 0.6   # 60% of slot width, tweak factor as needed

        # Quartile and whisker calculations
        stats = []
        for series in data:
            s = sorted(series)
            # Quartiles (Q1, Median, Q3)
            if len(s) >= 2:
                q = statistics.quantiles(s, n=4, method="exclusive")
                q1, q3 = q[0], q[2]
            else:
                q1, q3 = s[0], s[0]
            median = statistics.median(s)
            iqr = q3 - q1

            # Whiskers (Tukey rule: 1.5 * IQR)
            lower_cut = q1 - 1.5 * iqr
            upper_cut = q3 + 1.5 * iqr
            lower_whisker = min((v for v in s if v >= lower_cut), default=q1)
            upper_whisker = max((v for v in s if v <= upper_cut), default=q3)

            # Outliers
            outliers = [v for v in s if v < lower_whisker or v > upper_whisker]

            stats.append({
                "q1": q1,
                "median": median,
                "q3": q3,
                "lower_whisker": lower_whisker,
                "upper_whisker": upper_whisker,
                "outliers": outliers
            })

        # Scaling function (map values to SVG coordinates)
        def scale_y(val):
            return plot_bottom - (val - y_min) / (y_max - y_min) * (plot_bottom - plot_top)

            # === Begin SVG output ===
        buffer = io.StringIO()
        buffer.write(
            f"<svg xmlns='http://www.w3.org/2000/svg' width='{width}' height='{height}' "
            f"viewBox='0 0 {width} {height}' style='font-family:sans-serif'>\n"
        )
        buffer.write('  <rect width="100%" height="100%" fill="white"/>\n')

        # Title and description for accessibility
        buffer.write(f"<title>{title}</title>\n")
        buffer.write(f"<desc>Box plot with {n_cat} categories</desc>\n")

        # Chart title
        buffer.write(
            f"<text x='{(plot_left+plot_right)/2}' y='{margin}' "
            f"text-anchor='middle' font-size='16'>{title}</text>\n"
        )

        # Y axis line
        buffer.write(f"<line x1='{plot_left}' y1='{plot_top}' x2='{plot_left}' y2='{plot_bottom}' stroke='black'/>\n")
        # X axis line
        buffer.write(f"<line x1='{plot_left}' y1='{plot_bottom}' x2='{plot_right}' y2='{plot_bottom}' stroke='black'/>\n")

        # Y axis ticks and labels
        for i in range(num_ticks + 1):
            val = y_min + i * (y_max - y_min) / num_ticks
            y = scale_y(val)
            buffer.write(f"<line x1='{plot_left-5}' y1='{y}' x2='{plot_left}' y2='{y}' stroke='black'/>\n")
            buffer.write(f"<text x='{plot_left-10}' y='{y+4}' text-anchor='end' font-size='12'>{round(val,2)}</text>\n")

        # Dynamic offsets for axis labels
        max_label_len = max(len(str(lbl)) for lbl in labels)
        x_label_offset = 40 + max_label_len * 5
        max_y_label_len = max(len(str(round(y_min + i * (y_max - y_min) / num_ticks,2))) for i in range(num_ticks+1))
        y_label_offset = 30 + max_y_label_len * 6

        # Axis labels
        buffer.write(
            f"<text x='{(plot_left+plot_right)/2}' y='{plot_bottom+x_label_offset}' "
            f"text-anchor='middle' font-size='14'>{x_label}</text>\n"
        )
        buffer.write(
            f"<text x='{plot_left-y_label_offset}' y='{(plot_top+plot_bottom)/2}' text-anchor='middle' "
            f"font-size='14' transform='rotate(-90 {plot_left-y_label_offset},{(plot_top+plot_bottom)/2})'>{y_label}</text>\n"
        )

        # Draw boxes, whiskers, medians, outliers
        for i, stat in enumerate(stats):
            x_center = plot_left + (i + 0.5) * slot_width
            half_width = box_width / 2

            y_q1 = scale_y(stat["q1"])
            y_q3 = scale_y(stat["q3"])
            y_median = scale_y(stat["median"])
            y_low = scale_y(stat["lower_whisker"])
            y_high = scale_y(stat["upper_whisker"])

            # Box (Q1–Q3)
            buffer.write(
                f"<rect x='{x_center-half_width}' y='{y_q3}' width='{box_width}' height='{y_q1-y_q3}' "
                f"fill='{colour}' stroke='black'>\n"
            )
            buffer.write(f"<title>{labels[i]} Q1={stat['q1']}, Median={stat['median']}, Q3={stat['q3']}</title>\n")
            buffer.write("</rect>\n")

            # Median line
            buffer.write(
                f"<line x1='{x_center-half_width}' y1='{y_median}' x2='{x_center+half_width}' y2='{y_median}' "
                f"stroke='black' stroke-width='2'><title>{labels[i]} Median={stat['median']}</title></line>\n"
            )

            # Whiskers
            buffer.write(f"<line x1='{x_center}' y1='{y_q3}' x2='{x_center}' y2='{y_high}' stroke='black'/>\n")
            buffer.write(f"<line x1='{x_center}' y1='{y_q1}' x2='{x_center}' y2='{y_low}' stroke='black'/>\n")
            buffer.write(f"<line x1='{x_center-half_width/2}' y1='{y_high}' x2='{x_center+half_width/2}' y2='{y_high}' stroke='black'/>\n")
            buffer.write(f"<line x1='{x_center-half_width/2}' y1='{y_low}' x2='{x_center+half_width/2}' y2='{y_low}' stroke='black'/>\n")

            # Outliers
            for out in stat["outliers"]:
                y_out = scale_y(out)
                buffer.write(f"<circle cx='{x_center}' cy='{y_out}' r='3' fill='black'><title>{labels[i]} Outlier={out}</title></circle>\n")

            # X axis category labels
            buffer.write(
                f"<text x='{x_center}' y='{plot_bottom+20}' text-anchor='end' font-size='12' "
                f"transform='rotate(-45 {x_center},{plot_bottom+20})'>{labels[i]}</text>\n"
            )

        # Close SVG
        buffer.write("</svg>\n")

        # Write HTML wrapper with save button
        html_filename = filename
        html_content = f"""<!DOCTYPE html>
        <html>
        <head>
        <meta charset="utf-8">
        <title>{title}</title>
        <style>
            html, body {{
                height: 100%;
                margin: 0;
            }}
            .wrap {{
                width: 100vw;
                height: 100vh;
                display: flex;
                justify-content: center;
                align-items: center;
            }}
            svg {{
                max-width: 100vw;
                max-height: 100vh;
                width: 100%;
                height: auto;
                display: block;
                background: white;
                font-family: Arial, Helvetica, sans-serif;
            }}
            #saveBtn {{
                position: fixed;
                top: 10px;
                right: 10px;
                padding: 6px 12px;
                font-size: 14px;
                cursor: pointer;
            }}
        </style>
        </head>
        <body>
        <div class="wrap">
            {buffer.getvalue()}
        </div>
        <button id="saveBtn" onclick="downloadPNG()">Save as PNG</button>
        <script>
        function downloadPNG() {{
            const svg = document.querySelector("svg");
            const serializer = new XMLSerializer();
            const svgStr = serializer.serializeToString(svg);

            let width, height;
            if (svg.viewBox && svg.viewBox.baseVal) {{
                width = svg.viewBox.baseVal.width;
                height = svg.viewBox.baseVal.height;
            }} else {{
                width = svg.width.baseVal.value;
                height = svg.height.baseVal.value;
            }}

            const canvas = document.createElement("canvas");
            canvas.width = width;
            canvas.height = height;
            const ctx = canvas.getContext("2d");

            const img = new Image();
            img.onload = function() {{
                ctx.drawImage(img, 0, 0, width, height);
                const link = document.createElement("a");
                const safeTitle = "{title}".replace(/[^a-z0-9]+/gi, "_").toLowerCase();
                link.download = safeTitle + ".png";
                link.href = canvas.toDataURL("image/png");
                link.click();
            }};
            img.src = "data:image/svg+xml;base64," + btoa(unescape(encodeURIComponent(svgStr)));
        }}
        </script>
        </body>
        </html>"""

        with open(html_filename, "w", encoding="utf-8") as f:
            f.write(html_content)

        # Optionally open in browser
        if open_browser:
            import webbrowser
            webbrowser.open(html_filename)
 
# SWATClimate class
class SWATClimate():
    """An object for accessing the functionality of the SWATClimate object."""

    # ============================================================
    # PRIVATE METHODS AND CLASS ATTRIBUTES
    # ============================================================

    def __init__(self):
        self._in_dir = ""
        self._out_dir = ""
        self._start_time = None
        self._prog_count = 0
        self._prog_total = None
        self._curr_percent = 0
        self._prog_start_time = None
        self._allow_overwrite = False
        self._all_extensions = [".pcp",".tmp",".wnd",".slr",".hmd",".pet"]
        self._format_index = self._load_format_index()
        self._total_funcs = len([f for f in dir(__class__) if not f.startswith('_')])

    def __repr__(self):
        """If the SWATClimate object is returned, display a message."""
        return f"Object for accessing functionality of SWATClimate."

    def _filter_in_dir(self, file_ext="", include="", exclude=""):
        """Return a list of files in the input directory after applying filters.
        
        Parameters:

        file_ext (string, list): the extension of the file type to be returned, or a list of extensions to be returned. May be left blank to include all file extensions.
        
        include (string, list): a character, subtring, or list of characters and/or substrings that must be included in the file name for the file to be returned. May be left blank to leave files unfiltered.
        
        exclude (string, list): a character, subtring, or list of characters and/or substrings that must not be in the file name for the file to be returned. May be left blank to leave files unfiltered."""
        # normalize to lists
        if isinstance(file_ext, str): file_ext = [file_ext] if file_ext else []
        if isinstance(include, str): include = [include] if include else []
        if isinstance(exclude, str): exclude = [exclude] if exclude else []

        files = []
        for f in os.listdir(self._in_dir):
            # extension filter
            if file_ext and not any(f.endswith(ext) for ext in file_ext):
                continue
            # include filter
            if include and not any(i in f for i in include):
                continue
            # exclude filter
            if exclude and any(e in f for e in exclude):
                continue
            files.append(f)
        return files

    def _format_time(self,seconds, decimals):
            """Format time in seconds and return the formatted time.
            
            Parameters:
            
            seconds (integer): the time to be formatted.
            
            decimals (integer): the number of decimal places time values will be rounded to."""
            units = "seconds"
            if seconds / 3600 > 1:
                seconds /= 3600
                units = "hours"
            elif seconds / 60 > 1:
                seconds /= 60
                units = "minutes"
            if seconds == 1:
                units = units[:-1]
            return f"{round(seconds, decimals)} {units}"

    def _extension_handler(self, filename, target_ext, valid_exts=None):
        """Ensure 'filename' ends with a valid extension.
        
        Parameters:
        
        filename (string): the name of the file to ensure the extension of.
        
        target_ext (string): the extension to enforce.
        
        valid_exts (list, string): other valid extensions for this file type."""
        lower = filename.lower()
        # Normalize valid_exts
        if valid_exts is None:
            valid_exts = [target_ext]
        elif isinstance(valid_exts, str):
            valid_exts = [valid_exts]

        # 1. Already valid then return unchanged
        for ext in valid_exts:
            if lower.endswith(ext.lower()):
                return filename

        # 2. Replace any known extension
        for ext in self._all_extensions:
            if lower.endswith(ext.lower()):
                return filename[: -len(ext)] + target_ext

        # 3. No extension then append target_ext
        return filename + target_ext

    def _load_format_index(self):
        """Attempt to import the SWAT format index file and store it."""
        import json
        package_dir = os.path.dirname(os.path.abspath(__file__))
        path = os.path.join(package_dir, "format_index.json")
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}

    def _format_swat_value(self, val, width, max_val, fmt, invalid, decimals):
        """Format a numeric value according to SWAT fixed-width rules.

        Parameters:

        val (integer, float): the value to format.

        width (integer): total field width (e.g., 5 for 'xxx.x')

        decimals (integer): number of decimal places (e.g., 1 for PCP)"""
        try:
            vnum = float(val)
        except Exception:
            return invalid

        if vnum > max_val:
            vnum = max_val
        if vnum <= -99.0:
            return invalid

        v = round(vnum, decimals)

        s = fmt.format(v)

        s = s.zfill(width)

        return s

    # ============================================================
    # CORE INFRASTRUCTURE & METADATA
    # ============================================================

    def version(self):
        """Print the current version of SWATClimate."""
        print(f"SWATClimate v1.0.1")

    def view_manual(self):
        """Open a web browser to view the SWATClimate manual."""
        import webbrowser as wb
        package_dir = os.path.dirname(os.path.abspath(__file__))
        docs_dir = os.path.join(package_dir, "Docs")
        manual_path = os.path.join(docs_dir, "SWATClimateManual.html")
        wb.open_new_tab(manual_path)
    
    def display_format(self, dtype):
        """Display the SWAT format information for a given data type.

        Parameters:
    
        dtype (string): the SWAT data type to display information for. Must be one of: 'pcp', 'tmp', 'wnd', 'slr', 'hmd', or 'pet'."""
        if not self._format_index:
            print("No format index loaded.")
            return

        key = dtype.strip().lower()

        if key not in self._format_index:
            raise ValueError(
                f"Unknown data type '{dtype}'. Valid types: {', '.join(self._format_index.keys())}")

        info = self._format_index[key]

        print(f"\nSWAT Format: {key.upper()}")
        print("-" * 50)

        # High-level description
        if "description" in info:
            print(f"Description: {info['description']}\n")

        # Variables
        if "variables" in info:
            print("Variables:")
            for v in info["variables"]:
                print(f"  • {v}")
            print()

        # Field definitions
        if "fields" in info:
            print("Field definitions:")
            for field in info["fields"]:
                name = field.get("name", "")
                line = field.get("line", "")
                pos = field.get("position", "")
                fmt = field.get("format", "")
                f90 = field.get("f90_format", "")

                print(f"  - {name}")
                print(f"      line:       {line}")
                print(f"      position:   {pos}")
                print(f"      format:     {fmt}")
                print(f"      f90 format: {f90}")
            print()

    def display_total_functions(self):
        """Print the total number of functions in the SWATClimate object and the ClimateDataset class."""
        total = self._total_funcs + _ClimateDataset("pcp")._total_funcs
        print(f"Total number of functions in SWATClimate object and ClimateDataset object: {total}")
    
    def display_object_functions(self):
        """Print a list of all SWATClimate object methods."""
        print(f"Number of {__class__.__name__} functions: {len([f for f in dir(__class__) if not f.startswith('__') and not f.startswith('_')])}")
        for f in [f for f in dir(__class__) if not f.startswith("__") and not f.startswith('_')]:
            print(f)
    
    # ============================================================
    # CONFIGURATION AND STATE
    # ============================================================

    def set_overwrite_state(self,state):
        """Set the state for allowing SWATClimate to overwrite files when writing.
        
        Parameters:
        
        state (Boolean): flag to indicate if file overwrite is enabled."""
        self._allow_overwrite = state

    def get_overwrite_state(self):
        """Return the state for allowing SWATClimate to overwrite files when writing."""
        if self._allow_overwrite:
            return True
        else:
            return False
    
    def set_in_dir(self,path):
        """Set an input directory ('path') to read files from. Setting an input directory is not required when reading files, however, if an input directory has not been set a path must be specified along with the filename when reading files.

        Parameters:
        
        path (string): the path of the input directory."""
        if not isinstance(path, str):
            raise TypeError("Input directory must be a string.")

        # Normalize empty or None, clear directory
        if not path:
            self._in_dir = ""
            return

        # Strip trailing separators and re-add exactly one
        path = path.rstrip(os.sep) + os.sep

        self._in_dir = path
    
    def get_in_dir(self):
        """Return the input directory if an input directory has been set."""
        d = self._in_dir
        return d

    def set_out_dir(self,path):
        """Set an output directory ('path') to write files to. Setting an output directory is not required when writing files, however, if an output directory has not been set a path must be specified along with the filename when writing files.

        Parameters:
        
        path (string): the path of the output directory."""
        if not isinstance(path, str):
            raise TypeError("Output directory must be a string.")

        # Normalize empty or None, clear directory
        if not path:
            self._out_dir = ""
            return

        # Strip trailing separators and re-add exactly one
        path = path.rstrip(os.sep) + os.sep

        self._out_dir = path
    
    def get_out_dir(self):
        """Return the output directory if an output directory has been set."""
        d = self._out_dir
        return d

    # ============================================================
    # DIRECTORY AND FILE MANAGEMENT
    # ============================================================

    def create_directory(self,dir_name):
        """Attempt to create a directory ('dir_name').
        
        Parameters:
        
        dir_name (string): the name of the directory to create. No directory will be created if a folder with this name already exists in this location."""
        if not isinstance(dir_name, str):
            raise TypeError("Directory path must be a string.")

        # Normalize path (remove trailing separators)
        dir_name = dir_name.rstrip(os.sep)

        try:
            os.makedirs(dir_name, exist_ok=False)
        except FileExistsError:
            print("A folder with this name already exists at this location.")

    def open_file(self,filename=""):
        """Open a file ('filename') with the default program specified by the operating system.
        
        Parameters:
        
        filename (string): the name of the file to be opened, including the path and extension."""
        import subprocess
        import sys

        if not isinstance(filename, str):
            raise TypeError("File path must be a string.")

        # Normalize to an absolute path
        filename = os.path.abspath(filename)

        # Cross‑platform file opening
        try:
            if sys.platform.startswith("win"):
                os.startfile(filename)
            elif sys.platform.startswith("darwin"):
                subprocess.call(["open", filename])
            else:
                subprocess.call(["xdg-open", filename])
        except Exception as e:
            print("Error opening file:", e)

    def file_exists(self,filename):
        """Determine if a file ('filename') exists. Returns True or False.

        Parameters:

        filename (string): the name of the file to check for, including the path and extension."""
        if not isinstance(filename, str):
            raise TypeError("File path must be a string.")

        # Normalize to an absolute path
        filename = os.path.abspath(filename)

        return os.path.exists(filename)
 
    def directory_exists(self,path):
        """Determine if a directory ('path') exists. Returns True or False.

        Parameters:

        path (string): the name of the directory to check for."""
        if not isinstance(path, str):
            raise TypeError("Directory path must be a string.")

        # Normalize to an absolute path
        path = os.path.abspath(path)

        return os.path.isdir(path)

    def delete_file(self,filename): 
        """Attempt to delete a file ('filename'). Files are NOT sent to the recycle bin and cannot be recovered once deleted.

        Parameters:

        filename (string): the name of the file to delete, including the path and extension."""
        if not isinstance(filename, str):
            raise TypeError("File path must be a string.")

        # Normalize to an absolute path
        filename = os.path.abspath(filename)

        if os.path.isfile(filename):
            try:
                os.remove(filename)
            except Exception as e:
                print(f"Error deleting file: {e}")
        else:
            print(f"File '{filename}' does not exist.")

    def delete_directory(self,path): 
        """Attempt to delete a directory ('path') and all its contents. Directory and contents are NOT sent to the recycle bin and cannot be recovered once deleted.

        Parameters:

        path (string): the name of the directory to delete for, including the path and extension."""
        import shutil

        if not isinstance(path, str):
            raise TypeError("Directory path must be a string.")

        # Normalize to an absolute path
        path = os.path.abspath(path)

        if os.path.isdir(path):
            try:
                shutil.rmtree(path)
            except Exception as e:
                print(f"Error deleting directory: {e}")
        else:
            print(f"Directory '{path}' does not exist.")
  
    def num_files_in_input_dir(self,file_ext = "",include = "",exclude = ""):
        """Return the number of files in the input directory.

        Parameters:

        file_ext (string, list): the extension of the file type to be counted. May be left blank to include all file extensions.
        
        include (string, list): a character, subtring, or list of characters and/or substrings that must be included in the file name for the file to be counted. May be left blank to leave files unfiltered..
        
        exclude (string, list): a character, subtring, or list of characters and/or substrings that must not be in the file name for the file to be counted. May be left blank to leave files unfiltered.."""
        return len(self._filter_in_dir(file_ext,include,exclude))

    def get_files_in_input_dir(self,file_ext = "",include = "",exclude = ""):
        """Return a list of files in the input directory.

        Parameters:

        file_ext (string, list): the extension of the file type to be returned, or a list of extensions to be returned. May be left blank to include all file extensions.
        
        include (string, list): a character, subtring, or list of characters and/or substrings that must be included in the file name for the file to be returned. May be left blank to leave files unfiltered.
        
        exclude (string, list): a character, subtring, or list of characters and/or substrings that must not be in the file name for the file to be returned. May be left blank to leave files unfiltered."""
        f = self._filter_in_dir(file_ext,include,exclude)
        return f
    
    def get_file_size_in_input_dir(self,file_ext = "",include = "",exclude = "",fmt = "kb"):
        """Return a list of the sizes of files in the input directory.

        Parameters:

        file_ext (string, list): the extension of the file type to determine size of, or a list of extensions to determine size of. May be left blank to include all file extensions.
        
        include (string, list): a character, subtring, or list of characters and/or substrings that must be included in the file name for the file size to be determined. May be left blank to leave files unfiltered.
        
        exclude (string, list): a character, subtring, or list of characters and/or substrings that must not be in the file name for the file size to be determined. May be left blank to leave files unfiltered.
        
        fmt (string): the format of the file sizes to be returned. May be specified as "b" for bytes, "kb" for kilobytes, "mb" for megabytes, or "gb" for gigabytes."""
        def convert_size(size, fmt):
            if fmt == "b": return size
            elif fmt == "kb": return round(size / 1000, 2)
            elif fmt == "mb": return round(size / 1_000_000, 2)
            elif fmt == "gb": return round(size / 1_000_000_000, 2)
            else: raise ValueError(f"Unknown format: {fmt}")

        files = self._filter_in_dir(file_ext, include, exclude)
        return [convert_size(os.stat(os.path.join(self._in_dir, f)).st_size, fmt) for f in files]

    # ============================================================
    # TIMING AND PROCESSING UTILITIES
    # ============================================================

    def initialize_timer(self):
        """Initialize a timer to measure the processing time of a block of code. Returns start time for convenience."""
        from time import perf_counter
        self._start_time = perf_counter()
        return self._start_time

    def return_processing_time(self, decimals = 2):
        """Compute the processing time of a block of code. A timer must have been previously initialized. Returns a tuple of (processing time, units).
        
        Parameters: 
        
        decimals (integer): the number of decimals places the processing time will be rounded to."""
        if self._start_time != None:
            from time import perf_counter
            dur = perf_counter() - self._start_time
            units = "seconds"
            if dur/3600 > 1:
                dur /= 3600
                units = "hours"
            elif dur/60 > 1:
                dur /= 60
                units = "minutes"
            if dur == 1:
                units = units[:-1]
            return (round(dur,decimals), units)
        else:
            print("A timer has not been initialized.")
            return None

    def display_processing_time(self,decimals = 2):
        """Compute and print the processing time of a block of code. A timer must have been previously initialized.
        
        Parameters: 
        
        decimals (integer): the number of decimals places the processing time will be rounded to."""
        if self._start_time != None:
            from time import perf_counter
            dur = perf_counter() - self._start_time
            print(f"Processing completed in {self._format_time(dur,decimals)}.")
        else:
            print("A timer has not been initialized.")

    def initialize_progress_counter(self,total):
        """Initialize a progress counter to provide updates (percent complete) on the progress of iterative processing.
        
        Parameters:
        
        total (integer): the total number of iterations to provide progress updates for."""
        if not isinstance(total, int) or total <= 0:
            raise ValueError("Total iterations must be a positive integer.")
        from time import perf_counter
        self._prog_count = 0
        self._prog_total = total
        self._curr_percent = 0
        self._prog_start_time = perf_counter()

    def update_progress(self, display="percent", timing=None, decimals = 2):
        """Update an initialized progress counter and print the percent completion of an iterative process. Must be called within the iteration loop.
        
        Parameters:

        display (string): the format of the progress output. May be specified as "percent" to print the percent completion, "total" to print the iteration count, or "total_percent" to print both count and percent.
        
        timing (string): optional timing information to include. May be specified as "elapsed", "rate", "eta", "elapsed_rate", "elapsed_eta", "rate_eta", or "elapsed_rate_eta".
        
        decimals (integer): the number of decimals places the processing time will be rounded to."""
        if not isinstance(display, str):
            raise ValueError("'display' must be a string.")
        if display not in {"percent", "total", "total_percent"}:
            raise ValueError("'display' must be one of: 'percent', 'total', 'total_percent'.")

        if timing is not None:
            if not isinstance(timing, str):
                raise ValueError("'timing' must be a string or None.")
            valid_timing = {
                "elapsed", "rate", "eta",
                "elapsed_rate", "elapsed_eta",
                "rate_eta", "elapsed_rate_eta"
            }
            if timing not in valid_timing:
                raise ValueError("'timing' must be one of: " + ", ".join(sorted(valid_timing)) + ".")

        if self._prog_total is None:
            print("Progress counter has not been initialized.")
            return

        from time import perf_counter
        self._prog_count += 1
        percent = int((self._prog_count / self._prog_total) * 100)

        if percent > self._curr_percent:
            self._curr_percent = percent

            if display == "percent":
                output = f"Progress: {percent}%"
            if display == "total":
                output = f"Progress: {self._prog_count} of {self._prog_total}"
            if display == "total_percent":
                output = f"Progress: {self._prog_count} of {self._prog_total} {percent}%"

            if timing is not None:
                raw_elapsed = perf_counter() - self._prog_start_time
                raw_rate = self._prog_count / raw_elapsed if raw_elapsed > 0 else 0
                remaining = self._prog_total - self._prog_count
                raw_eta = remaining / raw_rate if raw_rate > 0 else None

                elapsed = self._format_time(raw_elapsed, decimals)
                eta = self._format_time(raw_eta, decimals) if raw_eta is not None else None

                timing_parts = []
                if "elapsed" in timing:
                    timing_parts.append(f"elapsed: {elapsed}")
                if "rate" in timing:
                    timing_parts.append(f"{round(raw_rate, decimals)} it/s")
                if "eta" in timing:
                    timing_parts.append(f"eta: {eta}" if eta is not None else "eta: --")
                output = output + " | " + " | ".join(timing_parts)

            print(output)

        if self._prog_count >= self._prog_total:
            self._prog_total = None
            self._curr_percent = 0

    def update_progress_bar(self, display="bar", length=50, timing=None, decimals = 2):
        """Update an initialized progress counter and print a progress bar displaying completion of an iterative process. Must be called within the iteration loop.
        
        Parameters:

        display (string): the format of the progress output. May be specified as "bar" to print only the progress bar, "percent" to print the progress bar with percent completion, "total" to print the progress bar with the iteration count, or "total_percent" to print the progress bar with both count and percent.
        
        length (integer): the length of the progress bar in characters. Should be between 5 and 100 characters.
        
        timing (string): optional timing information to include. May be specified as "elapsed", "rate", "eta", "elapsed_rate", "elapsed_eta", "rate_eta", or "elapsed_rate_eta".
        
        decimals (integer): the number of decimals places the processing time will be rounded to."""
        if not isinstance(display, str):
            raise ValueError("'display' must be a string.")
        if display not in {"bar", "percent", "total", "total_percent"}:
            raise ValueError("'display' must be one of: 'bar', 'percent', 'total', 'total_percent'.")
        if not isinstance(length, int):
            raise ValueError("'length' must be an integer.")
        if length < 5 or length > 100:
            raise ValueError("'length' must be between 5 and 100.")

        if timing is not None:
            if not isinstance(timing, str):
                raise ValueError("'timing' must be a string or None.")
            valid_timing = {
                "elapsed", "rate", "eta",
                "elapsed_rate", "elapsed_eta",
                "rate_eta", "elapsed_rate_eta"
            }
            if timing not in valid_timing:
                raise ValueError("'timing' must be one of: " + ", ".join(sorted(valid_timing)) + ".")

        if self._prog_total is None:
            print("Progress counter has not been initialized.")
            return

        from time import perf_counter
        self._prog_count += 1
        percent = int((self._prog_count / self._prog_total) * 100)

        if percent > self._curr_percent:
            self._curr_percent = percent
            num_chevs = int((percent / 100) * length)
            filled = ">" * num_chevs
            empty = "-" * (length - num_chevs)
            update_bar = f"[{filled}{empty}]"

            if display == "bar":
                output = update_bar
            if display == "percent":
                output = f"{update_bar} {percent}%"
            if display == "total":
                output = f"{update_bar} {self._prog_count} of {self._prog_total}"
            if display == "total_percent":
                output = f"{update_bar} {self._prog_count} of {self._prog_total} {percent}%"

            if timing is not None:
                raw_elapsed = perf_counter() - self._prog_start_time
                raw_rate = self._prog_count / raw_elapsed if raw_elapsed > 0 else 0
                remaining = self._prog_total - self._prog_count
                raw_eta = remaining / raw_rate if raw_rate > 0 else None

                elapsed = self._format_time(raw_elapsed, decimals)
                eta = self._format_time(raw_eta, decimals) if raw_eta is not None else None

                timing_parts = []
                if "elapsed" in timing:
                    timing_parts.append(f"elapsed: {elapsed}")
                if "rate" in timing:
                    timing_parts.append(f"{round(raw_rate, decimals)} it/s")
                if "eta" in timing:
                    timing_parts.append(f"eta: {eta}" if eta is not None else "eta: --")
                output = output + " | " + " | ".join(timing_parts)

            print(output, end="\r")

        if self._prog_count >= self._prog_total:
            print()
            self._prog_total = None
            self._curr_percent = 0

    # ============================================================
    # CLIMATEDATASET CREATION AND CONVERSION
    # ============================================================

    def new_cd(self,variable) -> _ClimateDataset:
        """Create a new empty ClimateDataset object to hold SWAT climate data.
        
        Parameters:
        
        variable (string): the string representing the climate variable the ClimateDataset will hold. Can be specified as "pcp", "tmp", "wnd", "slr", "hmd", or "pet"."""
        if not variable.lower() in ["pcp","tmp","wnd","slr","hmd","pet"]:
            raise ValueError("Unknown variable type. 'variable' must be one of 'pcp', 'tmp', 'wnd', 'slr', 'hmd', 'pet'.")
        return _ClimateDataset(variable)
    
    def load_example_pcp(self) -> _ClimateDataset:
        """Load an example precipitation dataset for experimentation and demonstration purposes and return a new ClimateDataset object."""
        package_dir = os.path.dirname(os.path.abspath(__file__))
        data_dir = os.path.join(package_dir, "Data")
        path = os.path.join(data_dir, "pcp.pcp")
        return self.read_pcp(path)
    
    def load_example_tmp(self) -> _ClimateDataset:
        """Load an example temperature dataset for experimentation and demonstration purposes and return a new ClimateDataset object."""
        package_dir = os.path.dirname(os.path.abspath(__file__))
        data_dir = os.path.join(package_dir, "Data")
        path = os.path.join(data_dir, "tmp.tmp")
        return self.read_tmp(path)

    def load_example_wnd(self) -> _ClimateDataset:
        """Load an example wind speed dataset for experimentation and demonstration purposes and return a new ClimateDataset object."""
        package_dir = os.path.dirname(os.path.abspath(__file__))
        data_dir = os.path.join(package_dir, "Data")
        path = os.path.join(data_dir, "wnd.wnd")
        return self.read_wnd(path,has_metadata=False)

    # ============================================================
    # READERS
    # ============================================================

    def read_raw_text(self,text_file, extension):
        """Attempt to read a raw text file ('text_file') and return the contents as a nested list. Data is not returned in a ClimateDataset object.

        Parameters:

        text_file (string): the name of the text file to be read, including the extension.
        
        extension (string): the extension of the file to be read."""
        # open file
        file = self._extension_handler(text_file,extension)
        if self._in_dir and os.path.dirname(file) == "":
            file = os.path.join(self._in_dir, file)
        
        with open(file, "r", encoding="utf-8") as f:
            return [line.rstrip("\n") for line in f.readlines()]

    def read_pcp(self,pcp_file, id_delim = ",", start_char = 8, width = 5, has_metadata = True) -> _ClimateDataset:
        """Attempt to read a SWAT-format precipitation file ('pcp_file') with a ".pcp" extension and store the data in a new ClimateDataset object.

        Parameters:
        
        pcp_file (string): the name of the precipitation file to be read, including the ".pcp" extension.

        id_delim (string): the delimiter to separate station IDs with.
        
        start_char (integer): for station metadata, the position where metadata values begin.
        
        width (integer): the width of each value in digits.
        
        has_metadata (Boolean): flag to indicate if file has station id, latitude, longitude, and elevation metadata."""
        file = self._extension_handler(pcp_file,".pcp")
        if self._in_dir and os.path.dirname(file) == "":
            file = os.path.join(self._in_dir, file)

        #open the file 
        with open(file,'r',encoding="utf-8") as f:
            lines = f.readlines()

        if has_metadata:
            try:
            # extract the station metadata
                stations_ids = lines[0][start_char:].strip().split(id_delim)
                stations_ids = [s for s in stations_ids if s]
                lat_line = lines[1][start_char:].strip()
                latitudes = [float(lat_line[i:i+width].strip()) for i in range(0, len(lat_line), width)]
                lon_line = lines[2][start_char:].strip()
                longitudes = [float(lon_line[i:i+width].strip()) for i in range(0, len(lon_line), width)]
                elev_line = lines[3][start_char:].strip()
                elevations = [int(elev_line[i:i+width].strip()) for i in range(0, len(elev_line), width)]
                data_start = 4
                if not len(stations_ids) == len(latitudes) == len(longitudes) == len(elevations):
                    raise ValueError(f"Station metadata lengths are inconsistent. id={len(stations_ids)}, lat={len(latitudes)}, lon={len(longitudes)}, elev={len(elevations)}")
            except Exception as e:
                raise ValueError(f"Failed to parse file metadata: {e}")
        else:
            data_start = 4
        
        # interate over remaining lines
        j_dates = []
        iso_dates = []
        records = []
        expected_length = len(stations_ids) if has_metadata else None
        for idx, line in enumerate(lines[data_start:]): 
            if not line.strip():
                continue

            # first extract the date from this line
            date = line[:7]
            j_dates.append(date)
            
            # convert to ISO format
            year = date[:4]
            day_of_year = date[4:]
            try:
                dt = datetime.datetime.strptime(year + day_of_year, "%Y%j")
            except ValueError:
                raise ValueError(f"Invalid Julian date: {date}")
            iso_dates.append(dt.strftime("%Y-%m-%d"))

            # remove the date from the line of data
            line = line[7:].strip()

            # the precipitation data for each station is width characters long, so iterate over this line and divide it into chunks corresponding to each station
            data = [line[i:i+width] for i in range(0,len(line),width)]

            # convert data value string to floating point decimal
            data = [float(d.strip()) for d in data]

            if not has_metadata and idx == 0:
                expected_length = len(data)
            if len(data) != expected_length:
                if has_metadata:
                    raise ValueError(f"Line {idx} has {len(data)} values, expected {expected_length} (stations)")
                else:
                    raise ValueError(f"Line {idx} has {len(data)} values, expected {expected_length} (from first line)")
            records.append(data)
        
        # create a new ClimateDataset and add the station metadata, variables, records, and dates
        cd = self.new_cd("pcp")
        if has_metadata:
            cd._metadata = {"id": stations_ids,"lon": longitudes,"lat": latitudes,"elev": elevations}
        cd._data = {"pcp": records}
        cd._dates = {"j_dates": j_dates,"iso_dates": iso_dates}

        return cd

    def read_tmp(self,tmp_file, id_delim = ",", start_char = 8, width = 10, has_metadata = True) -> _ClimateDataset:
        """Attempt to read a SWAT-format temperature file ('tmp_file') with a ".tmp" extension and store the data in a new ClimateDataset object.

        Parameters:
        
        tmp_file (string): the name of the temperature file to be read, including the ".tmp" extension.

        id_delim (string): the delimiter to separate station IDs with.
        
        start_char (integer): for station metadata, the position where metadata values begin.
        
        width (integer): the width of each value in digits.
        
        has_metadata (Boolean): flag to indicate if file has station id, latitude, longitude, and elevation metadata."""
        file = self._extension_handler(tmp_file,".tmp")
        if self._in_dir and os.path.dirname(file) == "":
            file = os.path.join(self._in_dir, file)

        #open the file 
        with open(file,'r',encoding="utf-8") as f:
            lines = f.readlines()

        if has_metadata:
            try:
            # extract the station metadata
                stations_ids = lines[0][start_char:].strip().split(id_delim)
                stations_ids = [s for s in stations_ids if s]
                lat_line = lines[1][start_char:].strip()
                latitudes = [float(lat_line[i:i+width].strip()) for i in range(0, len(lat_line), width)]
                lon_line = lines[2][start_char:].strip()
                longitudes = [float(lon_line[i:i+width].strip()) for i in range(0, len(lon_line), width)]
                elev_line = lines[3][start_char:].strip()
                elevations = [int(elev_line[i:i+width].strip()) for i in range(0, len(elev_line), width)]
                data_start = 4
                if not len(stations_ids) == len(latitudes) == len(longitudes) == len(elevations):
                    raise ValueError(f"Station metadata lengths are inconsistent. id={len(stations_ids)}, lat={len(latitudes)}, lon={len(longitudes)}, elev={len(elevations)}")
            except Exception as e:
                raise ValueError(f"Failed to parse file metadata: {e}")
        else:
            data_start = 4
        
        # interate over remaining lines
        j_dates = []
        iso_dates = []
        tmax_records = []
        tmin_records = []
        expected_length = len(stations_ids) if has_metadata else None
        for idx, line in enumerate(lines[data_start:]): 
            if not line.strip():
                continue

            # first extract the date from this line
            date = line[:7]
            j_dates.append(date)
            
            # convert to ISO format
            year = date[:4]
            day_of_year = date[4:]
            try:
                dt = datetime.datetime.strptime(year + day_of_year, "%Y%j")
            except ValueError:
                raise ValueError(f"Invalid Julian date: {date}")
            iso_dates.append(dt.strftime("%Y-%m-%d"))

            # remove the date from the line of data
            line = line[7:].strip()

            # the temperature data for each station is width characters long, so iterate over this line and divide it into chunks corresponding to each station
            data = [line[i:i+width] for i in range(0,len(line),width)]

            half = width // 2
            tmax_vals = []
            tmin_vals = []

            for block in data:
                tmax_str = block[:half].strip()
                tmin_str = block[half:].strip()

                # convert to floats
                tmax_vals.append(float(tmax_str))
                tmin_vals.append(float(tmin_str))

            if not has_metadata and idx == 0:
                expected_length = len(data)
            if len(data) != expected_length:
                if has_metadata:
                    raise ValueError(f"Line {idx} has {len(data)} values, expected {expected_length} (stations)")
                else:
                    raise ValueError(f"Line {idx} has {len(data)} values, expected {expected_length} (from first line)")
            tmax_records.append(tmax_vals)
            tmin_records.append(tmin_vals)
        
        # create a new ClimateDataset and add the station metadata, variables, records, and dates
        cd = self.new_cd("tmp")
        if has_metadata:
            cd._metadata = {"id": stations_ids,"lon": longitudes,"lat": latitudes,"elev": elevations}
        cd._data = {"tmax": tmax_records, "tmin": tmin_records}
        cd._dates = {"j_dates": j_dates,"iso_dates": iso_dates}

        return cd

    def read_wnd(self,wnd_file, id_delim = ",", start_char = 8, width = 8, has_metadata = True) -> _ClimateDataset:
        """Attempt to read a SWAT-format wind speed file ('wnd_file') with a ".wnd" extension and store the data in a new ClimateDataset object.

        Parameters:
        
        wnd_file (string): the name of the wind speed file to be read, including the ".wnd" extension.

        id_delim (string): the delimiter to separate station IDs with.
        
        start_char (integer): for station metadata, the position where metadata values begin.
        
        width (integer): the width of each value in digits.
        
        has_metadata (Boolean): flag to indicate if file has station id metadata."""
        file = self._extension_handler(wnd_file,".wnd")
        if self._in_dir and os.path.dirname(file) == "":
            file = os.path.join(self._in_dir, file)

        #open the file 
        with open(file,'r',encoding="utf-8") as f:
            lines = f.readlines()

        if has_metadata:
            try:
                # extract the station metadata
                stations_ids = lines[0][start_char:].strip().split(id_delim)
                stations_ids = [s for s in stations_ids if s]
                data_start = 1
            except Exception as e:
                raise ValueError(f"Failed to parse file metadata: {e}")
        else:
            data_start = 1
        
        # interate over remaining lines
        j_dates = []
        iso_dates = []
        records = []
        expected_length = len(stations_ids) if has_metadata else None
        for idx, line in enumerate(lines[data_start:]): 
            if not line.strip():
                continue

            # first extract the date from this line
            date = line[:7]
            j_dates.append(date)
            
            # convert to ISO format
            year = date[:4]
            day_of_year = date[4:]
            try:
                dt = datetime.datetime.strptime(year + day_of_year, "%Y%j")
            except ValueError:
                raise ValueError(f"Invalid Julian date: {date}")
            iso_dates.append(dt.strftime("%Y-%m-%d"))

            # remove the date from the line of data
            line = line[7:].strip()

            # the wind data for each station is width characters long, so iterate over this line and divide it into chunks corresponding to each station
            data = [line[i:i+width] for i in range(0,len(line),width)]

            # convert data value string to floating point decimal
            data = [float(d.strip()) for d in data]

            if not has_metadata and idx == 0:
                expected_length = len(data)
            if len(data) != expected_length:
                if has_metadata:
                    raise ValueError(f"Line {idx} has {len(data)} values, expected {expected_length} (stations)")
                else:
                    raise ValueError(f"Line {idx} has {len(data)} values, expected {expected_length} (from first line)")
            records.append(data)
        
        # create a new ClimateDataset and add the station metadata, variables, records, and dates
        cd = self.new_cd("wnd")
        if has_metadata:
            cd._metadata = {"id": stations_ids}
        cd._data = {"wnd": records}
        cd._dates = {"j_dates": j_dates,"iso_dates": iso_dates}

        return cd

    def read_slr(self,slr_file, id_delim = ",", start_char = 8, width = 8, has_metadata = True) -> _ClimateDataset:
        """Attempt to read a SWAT-format solar radiation file ('slr_file') with a ".slr" extension and store the data in a new ClimateDataset object.

        Parameters:
        
        slr_file (string): the name of the solar radiation file to be read, including the ".slr" extension.

        id_delim (string): the delimiter to separate station IDs with.
        
        start_char (integer): for station metadata, the position where metadata values begin.
        
        width (integer): the width of each value in digits.
        
        has_metadata (Boolean): flag to indicate if file has station id metadata."""
        file = self._extension_handler(slr_file,".slr")
        if self._in_dir and os.path.dirname(file) == "":
            file = os.path.join(self._in_dir, file)

        #open the file 
        with open(file,'r',encoding="utf-8") as f:
            lines = f.readlines()

        if has_metadata:
            try:
                # extract the station metadata
                stations_ids = lines[0][start_char:].strip().split(id_delim)
                stations_ids = [s for s in stations_ids if s]
                data_start = 1
            except Exception as e:
                raise ValueError(f"Failed to parse file metadata: {e}")
        else:
            data_start = 1
        
        # interate over remaining lines
        j_dates = []
        iso_dates = []
        records = []
        expected_length = len(stations_ids) if has_metadata else None
        for idx, line in enumerate(lines[data_start:]): 
            if not line.strip():
                continue

            # first extract the date from this line
            date = line[:7]
            j_dates.append(date)
            
            # convert to ISO format
            year = date[:4]
            day_of_year = date[4:]
            try:
                dt = datetime.datetime.strptime(year + day_of_year, "%Y%j")
            except ValueError:
                raise ValueError(f"Invalid Julian date: {date}")
            iso_dates.append(dt.strftime("%Y-%m-%d"))

            # remove the date from the line of data
            line = line[7:].strip()

            # the solar data for each station is width characters long, so iterate over this line and divide it into chunks corresponding to each station
            data = [line[i:i+width] for i in range(0,len(line),width)]

            # convert data value string to floating point decimal
            data = [float(d.strip()) for d in data]

            if not has_metadata and idx == 0:
                expected_length = len(data)
            if len(data) != expected_length:
                if has_metadata:
                    raise ValueError(f"Line {idx} has {len(data)} values, expected {expected_length} (stations)")
                else:
                    raise ValueError(f"Line {idx} has {len(data)} values, expected {expected_length} (from first line)")
            records.append(data)
        
        # create a new ClimateDataset and add the station metadata, variables, records, and dates
        cd = self.new_cd("slr")
        if has_metadata:
            cd._metadata = {"id": stations_ids}
        cd._data = {"slr": records}
        cd._dates = {"j_dates": j_dates,"iso_dates": iso_dates}

        return cd

    def read_hmd(self,hmd_file, id_delim = ",", start_char = 8, width = 8, has_metadata = True) -> _ClimateDataset:
        """Attempt to read a SWAT-format humidity file ('hmd_file') with a ".hmd" extension and store the data in a new ClimateDataset object.

        Parameters:
        
        hmd_file (string): the name of the humidity file to be read, including the ".hmd" extension.

        id_delim (string): the delimiter to separate station IDs with.
        
        start_char (integer): for station metadata, the position where metadata values begin.
        
        width (integer): the width of each value in digits.
        
        has_metadata (Boolean): flag to indicate if file has station id metadata."""
        file = self._extension_handler(hmd_file,".hmd")
        if self._in_dir and os.path.dirname(file) == "":
            file = os.path.join(self._in_dir, file)

        #open the file 
        with open(file,'r',encoding="utf-8") as f:
            lines = f.readlines()

        if has_metadata:
            try:
                # extract the station metadata
                stations_ids = lines[0][start_char:].strip().split(id_delim)
                stations_ids = [s for s in stations_ids if s]
                data_start = 1
            except Exception as e:
                raise ValueError(f"Failed to parse file metadata: {e}")
        else:
            data_start = 1
        
        # interate over remaining lines
        j_dates = []
        iso_dates = []
        records = []
        expected_length = len(stations_ids) if has_metadata else None
        for idx, line in enumerate(lines[data_start:]): 
            if not line.strip():
                continue

            # first extract the date from this line
            date = line[:7]
            j_dates.append(date)
            
            # convert to ISO format
            year = date[:4]
            day_of_year = date[4:]
            try:
                dt = datetime.datetime.strptime(year + day_of_year, "%Y%j")
            except ValueError:
                raise ValueError(f"Invalid Julian date: {date}")
            iso_dates.append(dt.strftime("%Y-%m-%d"))

            # remove the date from the line of data
            line = line[7:].strip()

            # the humidity data for each station is width characters long, so iterate over this line and divide it into chunks corresponding to each station
            data = [line[i:i+width] for i in range(0,len(line),width)]

            # convert data value string to floating point decimal
            data = [float(d.strip()) for d in data]

            if not has_metadata and idx == 0:
                expected_length = len(data)
            if len(data) != expected_length:
                if has_metadata:
                    raise ValueError(f"Line {idx} has {len(data)} values, expected {expected_length} (stations)")
                else:
                    raise ValueError(f"Line {idx} has {len(data)} values, expected {expected_length} (from first line)")
            records.append(data)
        
        # create a new ClimateDataset and add the station metadata, variables, records, and dates
        cd = self.new_cd("hmd")
        if has_metadata:
            cd._metadata = {"id": stations_ids}
        cd._data = {"hmd": records}
        cd._dates = {"j_dates": j_dates,"iso_dates": iso_dates}

        return cd

    def read_pet(self,pet_file, id_delim = ",", start_char = 8, width = 5, has_metadata = True) -> _ClimateDataset:
        """Attempt to read a SWAT-format potential evapotranspiration file ('pet_file') with a ".pet" extension and store the data in a new ClimateDataset object.

        Parameters:
        
        pet_file (string): the name of the potential evapotranspiration file to be read, including the ".pet" extension.

        id_delim (string): the delimiter to separate station IDs with.
        
        start_char (integer): for station metadata, the position where metadata values begin.
        
        width (integer): the width of each value in digits.
        
        has_metadata (Boolean): flag to indicate if file has station id metadata."""
        file = self._extension_handler(pet_file,".pet")
        if self._in_dir and os.path.dirname(file) == "":
            file = os.path.join(self._in_dir, file)

        #open the file 
        with open(file,'r',encoding="utf-8") as f:
            lines = f.readlines()

        if has_metadata:
            try:
                # extract the station metadata
                stations_ids = lines[0][start_char:].strip().split(id_delim)
                stations_ids = [s for s in stations_ids if s]
                data_start = 1
            except Exception as e:
                raise ValueError(f"Failed to parse file metadata: {e}")
        else:
            data_start = 1
        
        # interate over remaining lines
        j_dates = []
        iso_dates = []
        records = []
        expected_length = len(stations_ids) if has_metadata else None
        for idx, line in enumerate(lines[data_start:]): 
            if not line.strip():
                continue

            # first extract the date from this line
            date = line[:7]
            j_dates.append(date)
            
            # convert to ISO format
            year = date[:4]
            day_of_year = date[4:]
            try:
                dt = datetime.datetime.strptime(year + day_of_year, "%Y%j")
            except ValueError:
                raise ValueError(f"Invalid Julian date: {date}")
            iso_dates.append(dt.strftime("%Y-%m-%d"))

            # remove the date from the line of data
            line = line[7:].strip()

            # the potential evapotranspiration data for each station is width characters long, so iterate over this line and divide it into chunks corresponding to each station
            data = [line[i:i+width] for i in range(0,len(line),width)]

            # convert data value string to floating point decimal
            data = [float(d.strip()) for d in data]

            if not has_metadata and idx == 0:
                expected_length = len(data)
            if len(data) != expected_length:
                if has_metadata:
                    raise ValueError(f"Line {idx} has {len(data)} values, expected {expected_length} (stations)")
                else:
                    raise ValueError(f"Line {idx} has {len(data)} values, expected {expected_length} (from first line)")
            records.append(data)
        
        # create a new ClimateDataset and add the station metadata, variables, records, and dates
        cd = self.new_cd("pet")
        if has_metadata:
            cd._metadata = {"id": stations_ids}
        cd._data = {"pet": records}
        cd._dates = {"j_dates": j_dates,"iso_dates": iso_dates}

        return cd

    # ============================================================
    # WRITERS
    # ============================================================

    def write_pcp(self, cd, filename, start_char = 8, width = 5, decimals = 1):
        """Attempt to write the data stored in a precipitation ClimateDataset to a SWAT-format .pcp file with a ".pcp" extension.
        
        Parameters:
        
        cd (object): the ClimateDataset object to be written. Must be of datatype "pcp".

        filename (string): the name of the file to be written.

        start_char (integer): for station metadata, the position where metadata values begin.
        
        width (integer): the width of each value in digits.

        decimals (integer): the number of decimal places for each float value."""
        dtype = cd.get_dtype()
        if not dtype == "pcp":
            raise TypeError("ClimateDataset must be of datatype 'pcp'")
        if not cd._dates:
            raise ValueError("ClimateDataset must have dates to be written.")
        if cd.is_empty():
            raise ValueError("ClimateDataset has no data to be written.")

        # normalize extension
        filename = self._extension_handler(filename, "."+dtype)

        # Apply output directory
        if self._out_dir and os.path.dirname(filename) == "":
            filename = os.path.join(self._out_dir, filename)

        # Overwrite protection
        if not self._allow_overwrite and self.file_exists(filename):
            raise FileExistsError(f"File '{filename}' already exists and overwrite is disabled. To allow overwriting, set the 'allow_overwrite' attribute to True.")
        
        # write formatting for pcp
        whole_digits = width - (decimals + 1)  # +1 for decimal point
        max_val = float("9" * whole_digits) + (9 / (10 ** decimals))
        fmt = self._format_swat_value
        f = f"{{:.{decimals}f}}"
        invalid = "-99.0".zfill(width)

        if not cd._metadata:
            rows = ["","","",""]
        else:
            metadata = cd.get_metadata()
            stations = "Station".ljust(start_char) + ','.join([str(i) for i in metadata["id"]])
            latitude = "Lati".ljust(start_char) + ''.join([str(i).ljust(width) for i in metadata["lat"]])
            longitude = "Long".ljust(start_char) + ''.join([str(i).ljust(width) for i in metadata["lon"]])
            elev = "Elev".ljust(start_char) +  ''.join([str(i).ljust(width) for i in metadata["elev"]])
            rows = [stations.rstrip(),latitude.rstrip(),longitude.rstrip(),elev.rstrip()]

        dates = cd._dates["j_dates"]

        for i, rec in enumerate(cd.get_data()):
            row = [dates[i]]
            row.extend([fmt(val,width,max_val,f, invalid, decimals) for val in rec])
            row = ''.join(row)
            rows.append(row)
        
        output = "\n".join(rows) + "\n"
        with open(filename, "w", encoding="utf-8") as f:
            f.write(output)

    def write_tmp(self, cd, filename, start_char = 8, width = 10, decimals = 1):
        """Attempt to write the data stored in a temperature ClimateDataset to a SWAT-format .tmp file with a ".tmp" extension.
        
        Parameters:
        
        cd (object): the ClimateDataset object to be written. Must be of datatype "tmp".

        filename (string): the name of the file to be written.

        start_char (integer): for station metadata, the position where metadata values begin.
        
        width (integer): the width of each value in digits.

        decimals (integer): the number of decimal places for each float value."""
        dtype = cd.get_dtype()
        if not dtype == "tmp":
            raise TypeError("ClimateDataset must be of datatype 'tmp'")
        if not cd._dates:
            raise ValueError("ClimateDataset must have dates to be written.")
        if cd.is_empty():
            raise ValueError("ClimateDataset has no data to be written.")

        # normalize extension
        filename = self._extension_handler(filename, "."+dtype)

        # Apply output directory
        if self._out_dir and os.path.dirname(filename) == "":
            filename = os.path.join(self._out_dir, filename)

        # Overwrite protection
        if not self._allow_overwrite and self.file_exists(filename):
            raise FileExistsError(f"File '{filename}' already exists and overwrite is disabled. To allow overwriting, set the 'allow_overwrite' attribute to True.")
        
        # write formatting for pcp
        width = width//2
        whole_digits = width - (decimals + 1)  # +1 for decimal point
        max_val = float("9" * whole_digits) + (9 / (10 ** decimals))
        fmt = self._format_swat_value
        f = f"{{:.{decimals}f}}"
        invalid = "-99.0".zfill(width)

        if not cd._metadata:
            rows = ["","","",""]
        else:
            metadata = cd.get_metadata()
            stations = "Station".ljust(start_char) + ','.join([str(i) for i in metadata["id"]])
            latitude = "Lati".ljust(start_char) + ''.join([str(i).ljust(width*2) for i in metadata["lat"]])
            longitude = "Long".ljust(start_char) + ''.join([str(i).ljust(width*2) for i in metadata["lon"]])
            elev = "Elev".ljust(start_char) +  ''.join([str(i).ljust(width*2) for i in metadata["elev"]])
            rows = [stations.rstrip(),latitude.rstrip(),longitude.rstrip(),elev.rstrip()]

        dates = cd._dates["j_dates"]

        tmax, tmin = cd.get_data()

        for i, date in enumerate(dates):
            row = [date]
            tmax_day = tmax[i]
            tmin_day = tmin[i]
            for tmax_val, tmin_val in zip(tmax_day, tmin_day):
                t1 = fmt(tmax_val,width,max_val,f, invalid, decimals)
                t2 = fmt(tmin_val,width,max_val,f, invalid, decimals)
                row.append(t1 + t2)
            row = ''.join(row)
            rows.append(row)
        
        output = "\n".join(rows) + "\n"
        with open(filename, "w", encoding="utf-8") as f:
            f.write(output)

    def write_wnd(self, cd, filename, start_char = 8, width = 8, decimals = 3):
        """Attempt to write the data stored in a wind speed ClimateDataset to a SWAT-format .wnd file with a ".wnd" extension.
        
        Parameters:
        
        cd (object): the ClimateDataset object to be written. Must be of datatype "wnd".

        filename (string): the name of the file to be written.

        start_char (integer): for station metadata, the position where metadata values begin.
        
        width (integer): the width of each value in digits.

        decimals (integer): the number of decimal places for each float value."""
        dtype = cd.get_dtype()
        if not dtype == "wnd":
            raise TypeError("ClimateDataset must be of datatype 'wnd'")
        if not cd._dates:
            raise ValueError("ClimateDataset must have dates to be written.")
        if cd.is_empty():
            raise ValueError("ClimateDataset has no data to be written.")

        # normalize extension
        filename = self._extension_handler(filename, "."+dtype)

        # Apply output directory
        if self._out_dir and os.path.dirname(filename) == "":
            filename = os.path.join(self._out_dir, filename)

        # Overwrite protection
        if not self._allow_overwrite and self.file_exists(filename):
            raise FileExistsError(f"File '{filename}' already exists and overwrite is disabled. To allow overwriting, set the 'allow_overwrite' attribute to True.")
        
        # write formatting for pcp
        whole_digits = width - (decimals + 1)  # +1 for decimal point
        max_val = float("9" * whole_digits) + (9 / (10 ** decimals))
        fmt = self._format_swat_value
        f = f"{{:.{decimals}f}}"
        invalid = "-99.0".zfill(width)

        if not cd._metadata:
            rows = [""]
        else:
            metadata = cd.get_metadata()
            stations = "Station".ljust(start_char) + ','.join([str(i) for i in metadata["id"]])
            rows = [stations.rstrip()]

        dates = cd._dates["j_dates"]

        for i, rec in enumerate(cd.get_data()):
            row = [dates[i]]
            row.extend([fmt(val,width,max_val,f, invalid, decimals) for val in rec])
            row = ''.join(row)
            rows.append(row)
        
        output = "\n".join(rows) + "\n"
        with open(filename, "w", encoding="utf-8") as f:
            f.write(output)

    def write_slr(self, cd, filename, start_char = 8, width = 8, decimals = 3):
        """Attempt to write the data stored in a solar radiation ClimateDataset to a SWAT-format .slr file with a ".slr" extension.
        
        Parameters:
        
        cd (object): the ClimateDataset object to be written. Must be of datatype "slr".

        filename (string): the name of the file to be written.

        start_char (integer): for station metadata, the position where metadata values begin.
        
        width (integer): the width of each value in digits.

        decimals (integer): the number of decimal places for each float value."""
        dtype = cd.get_dtype()
        if not dtype == "slr":
            raise TypeError("ClimateDataset must be of datatype 'slr'")
        if not cd._dates:
            raise ValueError("ClimateDataset must have dates to be written.")
        if cd.is_empty():
            raise ValueError("ClimateDataset has no data to be written.")

        # normalize extension
        filename = self._extension_handler(filename, "."+dtype)

        # Apply output directory
        if self._out_dir and os.path.dirname(filename) == "":
            filename = os.path.join(self._out_dir, filename)

        # Overwrite protection
        if not self._allow_overwrite and self.file_exists(filename):
            raise FileExistsError(f"File '{filename}' already exists and overwrite is disabled. To allow overwriting, set the 'allow_overwrite' attribute to True.")
        
        # write formatting for pcp
        whole_digits = width - (decimals + 1)  # +1 for decimal point
        max_val = float("9" * whole_digits) + (9 / (10 ** decimals))
        fmt = self._format_swat_value
        f = f"{{:.{decimals}f}}"
        invalid = "-99.0".zfill(width)

        if not cd._metadata:
            rows = [""]
        else:
            metadata = cd.get_metadata()
            stations = "Station".ljust(start_char) + ','.join([str(i) for i in metadata["id"]])
            rows = [stations.rstrip()]

        dates = cd._dates["j_dates"]

        for i, rec in enumerate(cd.get_data()):
            row = [dates[i]]
            row.extend([fmt(val,width,max_val,f, invalid, decimals) for val in rec])
            row = ''.join(row)
            rows.append(row)
        
        output = "\n".join(rows) + "\n"
        with open(filename, "w", encoding="utf-8") as f:
            f.write(output)

    def write_hmd(self, cd, filename, start_char = 8, width = 8, decimals = 3):
        """Attempt to write the data stored in a humidity ClimateDataset to a SWAT-format .hmd file with a ".hmd" extension.
        
        Parameters:
        
        cd (object): the ClimateDataset object to be written. Must be of datatype "hmd".

        filename (string): the name of the file to be written.

        start_char (integer): for station metadata, the position where metadata values begin.
        
        width (integer): the width of each value in digits.

        decimals (integer): the number of decimal places for each float value."""
        dtype = cd.get_dtype()
        if not dtype == "hmd":
            raise TypeError("ClimateDataset must be of datatype 'hmd'")
        if not cd._dates:
            raise ValueError("ClimateDataset must have dates to be written.")
        if cd.is_empty():
            raise ValueError("ClimateDataset has no data to be written.")

        # normalize extension
        filename = self._extension_handler(filename, "."+dtype)

        # Apply output directory
        if self._out_dir and os.path.dirname(filename) == "":
            filename = os.path.join(self._out_dir, filename)

        # Overwrite protection
        if not self._allow_overwrite and self.file_exists(filename):
            raise FileExistsError(f"File '{filename}' already exists and overwrite is disabled. To allow overwriting, set the 'allow_overwrite' attribute to True.")
        
        # write formatting for pcp
        whole_digits = width - (decimals + 1)  # +1 for decimal point
        max_val = float("9" * whole_digits) + (9 / (10 ** decimals))
        fmt = self._format_swat_value
        f = f"{{:.{decimals}f}}"
        invalid = "-99.0".zfill(width)

        if not cd._metadata:
            rows = [""]
        else:
            metadata = cd.get_metadata()
            stations = "Station".ljust(start_char) + ','.join([str(i) for i in metadata["id"]])
            rows = [stations.rstrip()]

        dates = cd._dates["j_dates"]

        for i, rec in enumerate(cd.get_data()):
            row = [dates[i]]
            row.extend([fmt(val,width,max_val,f, invalid, decimals) for val in rec])
            row = ''.join(row)
            rows.append(row)
        
        output = "\n".join(rows) + "\n"
        with open(filename, "w", encoding="utf-8") as f:
            f.write(output)

    def write_pet(self, cd, filename, start_char = 8, width = 5, decimals = 1):
        """Attempt to write the data stored in a potential evaporation ClimateDataset to a SWAT-format .pet file with a ".pet" extension.
        
        Parameters:
        
        cd (object): the ClimateDataset object to be written. Must be of datatype "pet".

        filename (string): the name of the file to be written.

        start_char (integer): for station metadata, the position where metadata values begin.
        
        width (integer): the width of each value in digits.

        decimals (integer): the number of decimal places for each float value."""
        dtype = cd.get_dtype()
        if not dtype == "pet":
            raise TypeError("ClimateDataset must be of datatype 'pet'")
        if not cd._dates:
            raise ValueError("ClimateDataset must have dates to be written.")
        if cd.is_empty():
            raise ValueError("ClimateDataset has no data to be written.")

        # normalize extension
        filename = self._extension_handler(filename, "."+dtype)

        # Apply output directory
        if self._out_dir and os.path.dirname(filename) == "":
            filename = os.path.join(self._out_dir, filename)

        # Overwrite protection
        if not self._allow_overwrite and self.file_exists(filename):
            raise FileExistsError(f"File '{filename}' already exists and overwrite is disabled. To allow overwriting, set the 'allow_overwrite' attribute to True.")
        
        # write formatting for pcp
        whole_digits = width - (decimals + 1)  # +1 for decimal point
        max_val = float("9" * whole_digits) + (9 / (10 ** decimals))
        fmt = self._format_swat_value
        f = f"{{:.{decimals}f}}"
        invalid = "-99.0".zfill(width)

        if not cd._metadata:
            rows = [""]
        else:
            metadata = cd.get_metadata()
            stations = "Station".ljust(start_char) + ','.join([str(i) for i in metadata["id"]])
            rows = [stations.rstrip()]

        dates = cd._dates["j_dates"]

        for i, rec in enumerate(cd.get_data()):
            row = [dates[i]]
            row.extend([fmt(val,width,max_val,f, invalid, decimals) for val in rec])
            row = ''.join(row)
            rows.append(row)
        
        output = "\n".join(rows) + "\n"
        with open(filename, "w", encoding="utf-8") as f:
            f.write(output)
