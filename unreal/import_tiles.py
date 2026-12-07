"""
Nabeul City — import des tuiles dans Unreal Engine 5 (Tools > Execute Python Script).

1. Remplace TILES_DIR ci-dessous par le dossier web/world/<zone>/tiles de ton PC.
2. Ouvre le niveau dans lequel tu veux la ville (idéalement File > New Level > Open World), puis exécute ce script.

Version 0 : écrite d'après la documentation de l'API Python d'Unreal 5, pas encore testée dans l'éditeur.
"""
import glob
import os

import unreal

TILES_DIR = r"C:\Users\TON_NOM\Documents\nabeul-city\web\world\nabeul\tiles"   # <-- à adapter
DEST = "/Game/NabeulCity/Tiles"
MAT_PATH = "/Game/NabeulCity/M_NabeulVertexColor"
MAX_TILES = 0          # 0 = toutes ; mets 9 ou 25 pour un premier essai rapide
PLACE_IN_LEVEL = True  # place les maillages dans le niveau ouvert, à l'origine (0, 0, 0)

asset_tools = unreal.AssetToolsHelpers.get_asset_tools()
eal = unreal.EditorAssetLibrary


def vertex_color_material():
    """Matériau simple : couleur = couleurs de sommets du pipeline, rugosité 0,9."""
    if eal.does_asset_exist(MAT_PATH):
        return eal.load_asset(MAT_PATH)
    folder, name = MAT_PATH.rsplit("/", 1)
    mat = asset_tools.create_asset(name, folder, unreal.Material, unreal.MaterialFactoryNew())
    mel = unreal.MaterialEditingLibrary
    vc = mel.create_material_expression(mat, unreal.MaterialExpressionVertexColor, -400, 0)
    mel.connect_material_property(vc, "", unreal.MaterialProperty.MP_BASE_COLOR)
    rough = mel.create_material_expression(mat, unreal.MaterialExpressionConstant, -400, 200)
    rough.set_editor_property("r", 0.9)
    mel.connect_material_property(rough, "", unreal.MaterialProperty.MP_ROUGHNESS)
    mel.recompile_material(mat)
    eal.save_asset(MAT_PATH)
    return mat


def import_tiles(files):
    tasks = []
    for f in files:
        tid = os.path.splitext(os.path.basename(f))[0]
        t = unreal.AssetImportTask()
        t.set_editor_property("filename", f)
        t.set_editor_property("destination_path", f"{DEST}/{tid}")
        t.set_editor_property("automated", True)
        t.set_editor_property("replace_existing", True)
        t.set_editor_property("save", True)
        tasks.append(t)
    with unreal.ScopedSlowTask(len(tasks), "Import des tuiles de Nabeul City…") as st:
        st.make_dialog(True)
        for t in tasks:  # une à une pour pouvoir annuler et suivre l'avancement
            if st.should_cancel():
                break
            st.enter_progress_frame(1, os.path.basename(t.get_editor_property("filename")))
            asset_tools.import_asset_tasks([t])


def setup_and_place(mat):
    actors = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    meshes = [eal.load_asset(p) for p in eal.list_assets(DEST, recursive=True, include_folder=False)]
    meshes = [m for m in meshes if isinstance(m, unreal.StaticMesh)]
    with unreal.ScopedSlowTask(len(meshes), "Matériaux, collisions et placement…") as st:
        st.make_dialog(True)
        for m in meshes:
            if st.should_cancel():
                break
            st.enter_progress_frame(1, m.get_name())
            for i in range(len(m.get_editor_property("static_materials"))):
                m.set_material(i, mat)
            body = m.get_editor_property("body_setup")
            if body:
                name = m.get_name()
                solid = any(k in name for k in ("Batiments", "Murs", "Villas", "Sol", "Routes", "Trottoirs", "Plage",
                                                "Lit_oued", "Berges", "Parcs", "Cultures", "Vergers", "Foret",
                                                "Garrigue", "Prairie", "Pistes", "Terrains", "Cimetieres"))
                body.set_editor_property("collision_trace_flag",
                                         unreal.CollisionTraceFlag.CTF_USE_COMPLEX_AS_SIMPLE if solid
                                         else unreal.CollisionTraceFlag.CTF_USE_DEFAULT)
            eal.save_loaded_asset(m)
            if PLACE_IN_LEVEL:
                a = actors.spawn_actor_from_object(m, unreal.Vector(0, 0, 0))
                if a:
                    a.set_folder_path(f"NabeulCity/{m.get_path_name().split('/')[-2]}")


files = sorted(glob.glob(os.path.join(TILES_DIR, "*.glb")))
if MAX_TILES:
    files = files[:MAX_TILES]
if not files:
    unreal.log_error(f"Aucune tuile .glb dans {TILES_DIR} : vérifie TILES_DIR en haut du script.")
else:
    unreal.log(f"Nabeul City : {len(files)} tuiles à importer")
    material = vertex_color_material()
    import_tiles(files)
    setup_and_place(material)
    unreal.log("Nabeul City : import terminé. Place le Player Start au départ du héros (voir docs/UNREAL.md).")
