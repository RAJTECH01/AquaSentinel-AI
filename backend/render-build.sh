set -eu
pip install -r requirements.txt
curl -fSL --retry 3 --max-time 120 -o /tmp/aqua.csv https://nwdp.nwic.gov.in/dataset/ec277fd5-25d3-418e-90b2-5939691cbc22/resource/b8a99f60-4910-46a3-9907-fe5ab4305a38/download/ground_water_quality_manual_half_yearly_1972_2025.csv
python build_data.py /tmp/aqua.csv
python state_db.py /tmp/aqua.csv
python precompute.py
python build_quality.py /tmp/aqua.csv
