# Cuphead asset pipeline

Cuphead-specific asset preparation within the existing native 3DS repository. This stage does not run the original Unity executable on 3DS and does not yet produce playable gameplay.

Requirements on Windows: Python 3.9+, UnityPy and Pillow (install with py -m pip install UnityPy Pillow). Optional tex3ds from devkitPro enables .t3x conversion.

Commands:
    py tools\cuphead_builder\cuphead_pipeline.py probe "C:\Program Files (x86)\Steam\steamapps\common\Cuphead"
    py tools\cuphead_builder\cuphead_pipeline.py build "C:\Program Files (x86)\Steam\steamapps\common\Cuphead" --output build\cuphead3ds --max-sprites 500

The pipeline inventories the user's own AssetBundles, exports selected Sprite objects to a local PNG directory and, when tex3ds is available, converts them to .t3x. Outputs and proprietary game assets stay local and must not be committed. The report distinguishes successful asset preparation from native runtime/gameplay completion.
