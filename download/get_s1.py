"""Download Sentinel-1 IW GRD backscatter (sigma0, orthorectified) before and after the storm
from the Copernicus Data Space Ecosystem (Sentinel Hub Process API).

Needs CDSE_CLIENT_ID / CDSE_CLIENT_SECRET in .env (OAuth client from
https://shapps.dataspace.copernicus.eu/dashboard/ ).
First check pass dates in https://browser.dataspace.copernicus.eu and set S1_PRE / S1_POST /
S1_ORBIT_DIRECTION in config.py.

Output: data/raw/s1/pre.tif and data/raw/s1/post.tif  (bands: VV, VH, dataMask; linear sigma0)
Usage:  python download/get_s1.py
"""
import os
import shutil
import sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from dotenv import load_dotenv
from sentinelhub import (SHConfig, SentinelHubRequest, DataCollection, MimeType, BBox, CRS,
                         bbox_to_dimensions)
import config

load_dotenv(config.ROOT / ".env")
OUT = config.RAW / "s1"
OUT.mkdir(parents=True, exist_ok=True)

EVALSCRIPT = """//VERSION=3
function setup(){return {input:["VV","VH","dataMask"],output:{bands:3,sampleType:"FLOAT32"}};}
function evaluatePixel(s){return [s.VV, s.VH, s.dataMask];}"""


def sh_config():
    cfg = SHConfig()
    cfg.sh_client_id = os.getenv("CDSE_CLIENT_ID")
    cfg.sh_client_secret = os.getenv("CDSE_CLIENT_SECRET")
    if not cfg.sh_client_id or not cfg.sh_client_secret:
        sys.exit("Missing CDSE_CLIENT_ID / CDSE_CLIENT_SECRET in .env")
    cfg.sh_base_url = "https://sh.dataspace.copernicus.eu"
    cfg.sh_token_url = ("https://identity.dataspace.copernicus.eu/auth/realms/CDSE/"
                        "protocol/openid-connect/token")
    return cfg


def main():
    cfg = sh_config()
    s1 = DataCollection.SENTINEL1_IW.define_from("s1iw_cdse", service_url=cfg.sh_base_url)
    bbox = BBox(config.BBOX, crs=CRS.WGS84)
    size = bbox_to_dimensions(bbox, resolution=40)  # keep below the 2500 px API limit
    print("output size (px):", size)
    for tag, (start, end) in {"pre": config.S1_PRE, "post": config.S1_POST}.items():
        tmp = OUT / f"_{tag}"
        req = SentinelHubRequest(
            evalscript=EVALSCRIPT,
            input_data=[SentinelHubRequest.input_data(
                data_collection=s1, time_interval=(start, end), mosaicking_order="mostRecent",
                other_args={
                    "processing": {"backCoeff": "SIGMA0_ELLIPSOID", "orthorectify": True,
                                   "demInstance": "COPERNICUS_30"},
                    "dataFilter": {"acquisitionMode": "IW", "polarization": "DV",
                                   "orbitDirection": config.S1_ORBIT_DIRECTION}})],
            responses=[SentinelHubRequest.output_response("default", MimeType.TIFF)],
            bbox=bbox, size=size, config=cfg, data_folder=str(tmp))
        req.get_data(save_data=True)
        tif = next(tmp.rglob("response.tiff"))
        shutil.copy(tif, OUT / f"{tag}.tif")
        print(f"{tag}: {start}..{end} -> {OUT / (tag + '.tif')}")


if __name__ == "__main__":
    main()
