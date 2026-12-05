# 3D models

| File | Part | Source |
|---|---|---|
| `USB2_A_Vertical_JMEconn_USB-2.0AFZC13.7DDL-B.step` | JMEconn USB-2.0AFZC13.7DDL-B black vertical USB 2.0 Type-A (LCSC C55098024) | Made for this project from the maker's drawing ([`tools/make_port_model.py`](../tools/make_port_model.py)); no library has one |
| `SW_Cherry_MX_PCB.step` | Cherry MX PCB-mount key switch (LCSC C3316924, MX1A-11NW) | JLCEDA/EasyEDA official library |

The key switch comes from the JLCEDA/EasyEDA official library -- https://easyeda.com and https://lceda.cn. JLCEDA holds the
copyright to that model; its licence notice allows commercial use of the library inside
JLCEDA/EasyEDA. It is here so the board shows the real part in KiCad's 3D viewer and STEP export;
check the licence before redistributing it or using it commercially outside EasyEDA.

The TMUXHS221 (UQFN-10) uses KiCad's own generic model of the same outline. Everything else,
the GCT USB4105 USB-C receptacle included, uses the model KiCad's footprint already names.
