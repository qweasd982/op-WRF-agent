import os
import numpy as np
import pandas as pd
from netCDF4 import Dataset, num2date
from math import radians, sin, cos, sqrt, atan2
from datetime import datetime, timedelta

def haversine_km(lat1, lon1, lat2, lon2):
    R = 6371.0
    phi1, phi2 = radians(lat1), radians(lat2)
    dphi = radians(lat2 - lat1)
    dlambda = radians(lon2 - lon1)
    a = sin(dphi/2.0)**2 + cos(phi1)*cos(phi2)*sin(dlambda/2.0)**2
    c = 2 * atan2(sqrt(a), sqrt(1 - a))
    return R * c

class Evaluator:
    \"\"\"Evaluator compares model outputs (wrfout) against observation track CSV.
    Observation CSV must contain columns: time (ISO8601), lat, lon, wind (optional)
    \"\"\"
    def __init__(self, obs_csv: str = None, time_tolerance_hours: float = 3.0):
        self.obs_csv = obs_csv
        self.time_tolerance = timedelta(hours=time_tolerance_hours)
        self.obs_df = None
        if obs_csv:
            self.obs_df = pd.read_csv(obs_csv, parse_dates=['time'])

    def _read_model_track(self, wrfout_path: str):
        # For simplicity, assume wrfout_path is a single NetCDF file with time dimension
        ds = Dataset(wrfout_path)
        # Attempt to read common variables; fallbacks if variable names differ
        if 'U10' in ds.variables and 'V10' in ds.variables:
            u10 = ds.variables['U10'][:]  # time, y, x
            v10 = ds.variables['V10'][:]
            wind10 = np.sqrt(u10**2 + v10**2)
        elif 'U' in ds.variables and 'V' in ds.variables:
            # Some wrf outputs might have different names; this is a fallback and may be inaccurate.
            u10 = ds.variables['U'][:]
            v10 = ds.variables['V'][:]
            wind10 = np.sqrt(u10**2 + v10**2)
        else:
            raise KeyError('Cannot find U10/V10 variables in wrfout file.')

        # latitude/longitude grid variables (static)
        if 'XLAT' in ds.variables:
            lats = ds.variables['XLAT'][0, :, :] if ds.variables['XLAT'].ndim == 3 else ds.variables['XLAT'][:]
        elif 'lat' in ds.variables:
            lats = ds.variables['lat'][:]
        else:
            raise KeyError('Cannot find XLAT/lat in wrfout file.')

        if 'XLONG' in ds.variables:
            lons = ds.variables['XLONG'][0, :, :] if ds.variables['XLONG'].ndim == 3 else ds.variables['XLONG'][:]
        elif 'lon' in ds.variables:
            lons = ds.variables['lon'][:]
        else:
            raise KeyError('Cannot find XLONG/lon in wrfout file.')

        times = None
        if 'XTIME' in ds.variables:
            # XTIME is minutes since start; but safer to use Times variable if exists
            pass
        if 'Times' in ds.variables:
            times_var = ds.variables['Times'][:]  # array of char arrays
            # convert char arrays to string times like '2021-09-01_00:00:00'
            times = []
            for t in times_var:
                if isinstance(t, bytes):
                    ts = t.decode('utf-8')
                else:
                    # t is an array of characters possibly
                    ts = ''.join([c.decode('utf-8') if isinstance(c, bytes) else str(c) for c in t]).strip()
                # try to parse
                try:
                    dt = datetime.strptime(ts.replace('_', ' '), '%Y-%m-%d %H:%M:%S')
                except Exception:
                    try:
                        dt = datetime.strptime(ts, '%Y-%m-%d_%H:%M:%S')
                    except Exception:
                        dt = None
                times.append(dt)
        elif 'time' in ds.variables:
            try:
                times = ds.variables['time'][:]
            except Exception:
                times = None

        # For each time step, find the grid point of maximum 10m wind and return lat/lon/wind
        model_points = []
        for t_idx in range(wind10.shape[0]):
            w = wind10[t_idx, :, :]
            # find index of max wind
            flat_idx = int(np.argmax(w))
            iy, ix = np.unravel_index(flat_idx, w.shape)
            model_points.append({
                'time': times[t_idx] if times else None,
                'lat': float(lats[iy, ix]),
                'lon': float(lons[iy, ix]),
                'wind': float(w[iy, ix])
            })
        ds.close()
        return model_points

    def _match_obs_model(self, model_points):
        if self.obs_df is None:
            raise ValueError('No observation CSV provided to Evaluator.')
        obs = self.obs_df.copy()
        # ensure obs times are timezone-naive datetimes
        obs['time'] = pd.to_datetime(obs['time']).dt.tz_localize(None)
        model_df = pd.DataFrame(model_points)
        model_df['time'] = pd.to_datetime(model_df['time']).dt.tz_localize(None)
        matches = []
        for _, o in obs.iterrows():
            # find nearest model time
            mdiffs = (model_df['time'] - o['time']).abs()
            idx = mdiffs.idxmin()
            if mdiffs.loc[idx] <= self.time_tolerance:
                m = model_df.loc[idx]
                dkm = haversine_km(o['lat'], o['lon'], m['lat'], m['lon'])
                wind_err = None
                if 'wind' in o and not pd.isna(o['wind']):
                    wind_err = abs(float(o['wind']) - float(m['wind']))
                matches.append({
                    'obs_time': o['time'],
                    'obs_lat': float(o['lat']),
                    'obs_lon': float(o['lon']),
                    'obs_wind': float(o['wind']) if 'wind' in o and not pd.isna(o['wind']) else None,
                    'model_time': m['time'],
                    'model_lat': float(m['lat']),
                    'model_lon': float(m['lon']),
                    'model_wind': float(m['wind']),
                    'distance_km': dkm,
                    'wind_error': wind_err
                })
        return pd.DataFrame(matches)

    def evaluate(self, wrfout_path: str):
        if not os.path.exists(wrfout_path):
            return {'success': False, 'score': -999, 'reason': 'no output'}
        model_points = self._read_model_track(wrfout_path)
        matched = self._match_obs_model(model_points)
        if matched.empty:
            return {'success': False, 'score': -998, 'reason': 'no matches within time tolerance'}
        track_mean_km = float(matched['distance_km'].mean())
        track_rmse = float((matched['distance_km']**2).mean()**0.5)
        wind_errors = matched['wind_error'].dropna()
        intensity_rmse = float((wind_errors**2).mean()**0.5) if not wind_errors.empty else None
        # Composite score: negative weighted sum (higher is better -> invert)
        # We normalize roughly: score = 100 - (track_mean_km / 10) - (intensity_rmse or 0)
        score = 100.0 - (track_mean_km / 10.0) - (intensity_rmse or 0.0)
        return {
            'success': True,
            'score': float(score),
            'metrics': {
                'track_mean_km': track_mean_km,
                'track_rmse_km': track_rmse,
                'intensity_rmse_m_s': intensity_rmse,
                'matches': int(len(matched))
            }
        }
