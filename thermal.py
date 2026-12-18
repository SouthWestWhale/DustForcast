"""Case-study AHI infrared brightness temperatures. Times are nominal scan starts."""
import bz2
from datetime import datetime
from hashlib import sha256
from pathlib import Path
import struct
import tempfile

from observations import fetch, save, manifest, ThreadPoolExecutor
from science import CACHE, LAT, LON, Transformer, np, netCDF4, create_grid, EPOCH


def brightness(compressed, band):
    return decode_segment(compressed, band)[0]


def decode_segment(compressed, band):
    """Return unscreened kelvin, source counts, zero-based full-disk indices and HSD headers."""
    data = bz2.decompress(compressed)
    pos, headers = 0, {}
    for k in range(1,12):
        if data[pos] != k:
            raise ValueError("Unexpected HSD header order")
        n = struct.unpack_from("<I" if k == 10 else "<H", data, pos+1)[0]
        headers[k] = data[pos:pos+n]
        pos += n
    bits, nx, ny, compression = struct.unpack_from("<HHHB",headers[2],3)
    sublon, cx, cy, ox, oy, distance, a, b = struct.unpack_from("<dIIffddd",headers[3],3)
    number, wavelength, valid_bits, bad, outside, gain, offset, c0, c1, c2, _, _, _, c, h, k = struct.unpack_from("<HdHHH11d",headers[5],3)
    _, _, line1 = struct.unpack_from("<BBH",headers[7],3)
    if (bits,compression,number) != (16,0,band):
        raise ValueError("Unexpected HSD layout")
    height = (distance-a)*1000
    proj = f"+proj=geos +sweep=y +lon_0={sublon} +a={a*1000} +b={b*1000} +h={height}"
    x, y = Transformer.from_crs(4326,proj,always_xy=True).transform(LON,LAT)
    col = np.rint(ox + np.degrees(x/height)*cx/65536 - 1).astype(int)
    row = np.rint(oy - np.degrees(y/height)*cy/65536 - line1).astype(int)
    if col.min()<0 or row.min()<0 or col.max()>=nx or row.max()>=ny:
        raise ValueError("ROI crosses HSD segment edge")
    count = np.frombuffer(data,dtype="<u2",offset=pos).reshape(ny,nx)[row,col]
    radiance = (gain*count+offset)*1e6
    radiance[(count==bad)|(count==outside)|(count>=2**valid_bits)|(radiance<=0)] = np.nan
    wl = wavelength*1e-6
    effective = h*c/(k*wl*np.log1p(2*h*c**2/(wl**5*radiance)))
    return c0+c1*effective+c2*effective**2, count, row + line1 - 1, col, headers


def event(day, slots):
    key = f"{day}-ahi-{slots[0]}-{slots[-1]}"
    if manifest(key).exists():
        return
    sources = []
    with tempfile.TemporaryDirectory(dir=CACHE) as tmp:
        path = Path(tmp)/"thermal.nc"
        with netCDF4.Dataset(path, "w") as ds:
            create_grid(ds, spatial_only=True)
            ds.title = "Himawari-9 AHI brightness temperature, nominal 2 km at nadir, nearest pixel"
            ds.references = "JMA Himawari Standard Data User's Guide v1.3"
            ds.createDimension("time", len(slots))
            t = ds.createVariable("time","i8",("time",))
            t.units = "seconds since 1970-01-01 00:00:00 UTC"
            bands = (11,13,15)
            for band in bands:
                v = ds.createVariable(f"bt{band}","f4",("time","y","x"),zlib=True,fill_value=np.nan)
                v.units, v.coordinates, v.grid_mapping = "K","lat lon","crs"
            with ThreadPoolExecutor(3) as pool:
                for i,slot in enumerate(slots):
                    stamp = datetime.strptime(day+slot,"%Y-%m-%d%H%M")
                    t[i] = (stamp-EPOCH).total_seconds()
                    urls = [f"https://noaa-himawari9.s3.amazonaws.com/AHI-L1b-FLDK/{stamp:%Y/%m/%d/%H%M}/"
                            f"HS_H09_{stamp:%Y%m%d_%H%M}_B{band}_FLDK_R20_S0410.DAT.bz2" for band in bands]
                    for url,band,raw in zip(urls,bands,pool.map(fetch,urls)):
                        values = brightness(raw,band)
                        print(slot, band, np.nanmin(values), np.nanmax(values), flush=True)
                        ds[f"bt{band}"][i] = values
                        sources.append(dict(url=url,sha256=sha256(raw).hexdigest()))
        save(key,dict(kind="thermal",source=sources,epsg=32647),{"nc":path.read_bytes()})


if __name__ == "__main__":
    event("2026-10-24", ["0020","0050","0120","0150","0220"])
