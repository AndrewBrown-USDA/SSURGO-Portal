SSURGO Portal
=============

Requirements
------------
This package requires 64-bit CPython 3.12.16 on Windows. The package includes
the locked Python dependency wheelhouse, including GDAL. uv is not required on
the user's computer.

On first run, the application installs its dependencies from the included
wheelhouse without accessing a Python package index.

Extract and run
---------------
1. Extract SSURGO_Portal-<version>.zip to a folder.
2. Open that folder and run SSURGO_Portal.pyz. If your computer does not
   associate .pyz files with Python, open Command Prompt in the folder
   and run: C:\Path\To\Python312\python.exe SSURGO_Portal.pyz
   Replace that example path with the python.exe for Python 3.12.16.

Replace an older copy
---------------------
Close SSURGO Portal and its command window before updating. Extract the
new ZIP and use the new SSURGO_Portal.pyz in place of the older copy.
You may delete the old .pyz after confirming the new copy runs.
