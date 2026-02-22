# SWATClimate  
*A zero‑dependency Python library for working with SWAT-format climate data.*

SWATClimate is a pure‑Python toolkit for reading, analyzing, and visualizing SWAT-format climate data. SWATClimate is built around two core components:

- **The SWATClimate API** — manages file I/O, directory handling, and workflow utilities.
- **The ClimateDataset object** — a dedicated structure for storing, cleaning, reshaping, analyzing, and visualizing climate data.  

Together, these components support a wide range of real‑world workflows, from data ingestion to final visualization.

---

## Features

### **Zero Dependencies**
SWATClimate runs anywhere Python runs — no installation, no environment conflicts, no external libraries.

### **Unified Top‑Level API**
The `SWATClimate` class provides:

- File input/output for all SWAT climate formats.  
- Directory and file management  
- Workflow utilities (timers, progress counters, manual viewer)  

### **Powerful ClimateDataset Object**
The `ClimateDataset` object supports:

- Managing metadata
- Station and record access  
- Data cleaning and restructuring  
- Data display and inspection
- Inspect structure: variables, units, dates, dimensions
- Filter by date, variable, extent, or metadata  
- Handle missing data, leap years, and continuity gaps
- Descriptive, summary, and rolling statistics
- An internal statistics cache  
- Correlation and regression 
- Aggregate or extend datasets over time 
- Built‑in HTML/SVG plotting  
- CSV export for stations, metadata, and statistics

### **Format Support**
SWATClimate can read and write:

- pcp
- tmp
- wnd
- slr
- hmd
- pet

All readers return a `ClimateDataset` object.  
All writers accept one.

## Download & Setup

### **Download**
- Visit the SWATClimate GitHub page  
- Click **Code → Download ZIP**  
- Save the ZIP file to your preferred directory  

### **Setup**
- Unzip the downloaded file  
- Copy the `SWATClimate/` folder into the same directory as your Python script  
- Import and use. No installation required

```python
from SWATClimate import SWATClimate
sc = SWATClimate()
```
---

## Documentation

A full manual is included in:

```
SWATClimate/Docs/SWATClimateManual.html
```

You can also open it programmatically:

```python
sc.view_manual()
```

---

## License

SWATClimate is released under the MIT License.  
See `LICENSE` for details.