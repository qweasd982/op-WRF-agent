from typing import Dict, Any

class ReflexionAgent:
    """
    Generate a short textual reflection from evaluation metrics and propose simple parameter changes.
    The memory model in the original repo stores textual reflections; here we follow that pattern.
    """
    def __init__(self):
        pass

    def analyze(self, eval_info: Dict[str, Any]) -> str:
        if not eval_info.get('success', False):
            return f"Run failed or produced no matches: {eval_info.get('reason', 'unknown')}."
        m = eval_info.get('metrics', {})
        tm = m.get('track_mean_km', None)
        ir = m.get('intensity_rmse_m_s', None)
        parts = []
        if tm is not None:
            parts.append(f\"Track mean error = {tm:.1f} km.\")
        if ir is not None:
            parts.append(f\"Intensity RMSE = {ir:.2f} m/s.\")
        # Simple interpretation
        if tm is not None and tm > 200:
            parts.append(\"Track error large: likely large-scale steering or boundary forcing mismatch.\")
        elif tm is not None and tm > 80:
            parts.append(\"Moderate track error: consider tuning dynamics or boundary relaxation.\")
        else:
            parts.append(\"Track error small.\")
        if ir is not None and ir > 5:
            parts.append(\"Intensity error large: consider microphysics and PBL schemes or resolution.\")
        elif ir is not None:
            parts.append(\"Intensity error acceptable.\")
        return ' '.join(parts)

    def propose(self, reflection_text: str) -> Dict[str, Any]:
        # Heuristic proposals: map textual cues to namelist parameter adjustments
        proposals = {}
        rt = reflection_text.lower()
        if 'track error large' in rt or 'large-scale' in rt:
            # Suggest changing boundary-related or cumulus scheme
            proposals['physics:cu_physics'] = 1  # try different cumulus
            proposals['dynamics:time_step'] = 60  # reduce timestep to improve dynamics
        if 'intensity error large' in rt:
            proposals['physics:mp_physics'] = 8  # try WSM6 or similar microphysics
            proposals['physics:bl_pbl_physics'] = 2  # change PBL scheme
        # default mild exploration if empty
        if not proposals:
            proposals['physics:mp_physics'] = 3
            
        return proposals
