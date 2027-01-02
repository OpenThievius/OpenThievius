# SPDX-License-Identifier: AGPL-3.0-or-later
"""Records the game reads under two names have one layout on a host: the camera move of a scene, the sticks a turret aims with and the values of
a script. When they differ, every scene ends with the camera thrown behind the player, a turret does not tilt, and a tank driven by a script
flies away. Needs a sly2-decomp checkout and clang++."""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HOST = ROOT / "port" / "sly2" / "host"
sys.path.insert(0, str(ROOT / "port" / "tools"))
import sly2  # noqa: E402
import stage_sly2  # noqa: E402


def source_checkout():
    candidate = Path(os.environ.get(sly2.SOURCE_ENVIRONMENT) or sly2.DEFAULT_SOURCE).expanduser()
    return candidate if (candidate / sly2.MANIFEST).exists() else None


@unittest.skipUnless(shutil.which("clang++") and source_checkout(), "needs a sly2-decomp checkout and clang++")
class RecordViews(unittest.TestCase):
    # a unit's other functions are dropped, and with them the game's data they name
    LINK_ONLY_WHAT_IS_USED = (("-Wl,-undefined,dynamic_lookup", "-Wl,-dead_strip") if sys.platform == "darwin" else
                              ("-no-pie", "-Wl,--unresolved-symbols=ignore-all", "-ffunction-sections", "-Wl,--gc-sections"))

    @classmethod
    def setUpClass(cls):
        directory = tempfile.TemporaryDirectory()
        cls.addClassCleanup(directory.cleanup)
        source = source_checkout().resolve()
        classified = sly2.classify_functions(sly2.read_tsv(source / sly2.MANIFEST), sly2.read_tsv(source / sly2.INLINE_FUNCTIONS),
                                             sly2.read_tsv(source / sly2.BLOCKERS))
        cls.staged = Path(stage_sly2.stage(source, Path(directory.name), classified)["staged_root"])

    def check(self, headers, *claims, before=""):
        program = before + "".join('#include "%s"\n' % header for header in headers) + "".join("static_assert(%s);\n" % claim for claim in claims)
        done = subprocess.run(["clang++", "-std=c++20", "-w", "-fsyntax-only", "-I", str(self.staged / "include"), "-I", str(HOST), "-x", "c++", "-"],
                              input=program, capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr[:3000])

    def run_unit(self, unit, body):
        """What a program that includes a unit of the game prints."""
        with tempfile.TemporaryDirectory() as directory:
            source, program = Path(directory) / "program.cpp", Path(directory) / "program"
            source.write_text('#include <stdio.h>\n#include "%s"\n#include "timedcall.h"\n%s' % (self.staged / "src" / unit, body))
            done = subprocess.run(["clang++", "-std=c++20", "-w", *self.LINK_ONLY_WHAT_IS_USED,
                                   "-I", str(self.staged / "include"), "-I", str(HOST), str(source), "-o", str(program)], capture_output=True, text=True)
            self.assertEqual(done.returncode, 0, done.stderr[:3000])
            return subprocess.run([str(program)], capture_output=True, text=True, check=True).stdout.split()

    def test_only_a_shape_with_moving_vertices_moves_them(self):
        """The hull of a player who stands up after a crawl grows back this way; else every slope holds the player."""
        self.assertEqual(self.run_unit("so-po/ProjectSoTransform.cpp", """
            static int moved[2];
            alignas(16) char room[sizeof(SO)];
            alignas(16) char shapes[2 * sizeof(GEOM)];
            extern "C" {
            void CacheSoGeomWorlds(SO *) {}
            void IntegrateCloth(GEOM *pgeom, float) { moved[pgeom - (GEOM *)shapes]++; }
            void UpdateGeomShapeWorld(GEOM *) {}
            void bevy_physics_driven_22de88(ALO *) {}
            CLOCK g_2dded0;
            }
            int main() {
                SO *pso = (SO *)room;
                pso->cgeom = 2, pso->ageom = (GEOM *)shapes;
                pso->ageom[1].plvo = (GEOMLVO *)room;
                ProjectSoTransform(pso);
                printf("%d %d", moved[0], moved[1]);
            }"""), ["0", "1"])

    def test_a_script_takes_the_whole_part_of_a_number(self):
        self.assertEqual(self.run_unit("unsorted/fun_001236d8.cpp", """
            alignas(16) char room[2][sizeof(CRef)];
            int main() {
                CRef *result = (CRef *)room[0], *argument = (CRef *)room[1];
                argument->m_tagk = TAGK_F32; argument->m_tag.m_g = -3.75f;
                func_001236D8(result, nullptr, argument);
                printf("%d %d", result->m_tagk == TAGK_S32, result->m_tag.m_n);
            }"""), ["1", "-3"])

    def test_a_script_joins_the_flags_of_a_list(self):
        self.assertEqual(self.run_unit("unsorted/RefOpBitwiseOr.cpp", """
            alignas(16) char room[2][sizeof(CRef)], items[2][sizeof(CPair)];
            int main() {
                CRef *result = (CRef *)room[0], *argument = (CRef *)room[1];
                CPair *first = (CPair *)items[0], *second = (CPair *)items[1];
                first->ref.m_tagk = second->ref.m_tagk = TAGK_S32;
                first->ref.m_tag.m_n = 4; second->ref.m_tag.m_n = 1;
                first->next = second;
                argument->m_tagk = TAGK_Pair; argument->m_tag.m_ppair = first;
                RefOpBitwiseOr((char *)result, 0, (LINKEDSOURCE *)argument);
                printf("%d %d", result->m_tagk == TAGK_S32, result->m_tag.m_n);
            }"""), ["1", "5"])

    def test_a_queued_touch_keeps_the_whole_address_of_what_was_touched(self):
        self.assertEqual(self.run_unit("rodata/new_17dd70_2a5630.cpp", """
            template <typename Argument> int width(void (*)(SOHIT *, Argument)) { return sizeof(Argument) == sizeof(void *); }
            template <typename Argument> int width(void (SOHIT::*)(Argument)) { return sizeof(Argument) == sizeof(void *); }
            int main() { printf("%d %d", width(CallSohitSlot82), width(&SOHIT::Slot82)); }
        """), ["1", "1"])

    def test_a_menu_movie_takes_the_place_of_those_let_go(self):
        self.assertEqual(self.run_unit("po-screen/PrepareBlotMovie.cpp", """
            #define memset game_memset
            #define strlen game_strlen
            #include "%s"
            SW g_sw;
            char g_vtableGlobalArena[0x100];
            extern "C" {
            int g_2be538;
            ARENAVIEW g_arenaBlotStream;
            void sly2_host_set_vptr(void *, void *const *) {}
            void *CStackFrame_Construct(void *frame) { return frame; }
            void CStackFrame_Destructor(void *, int) {}
            void *AllocateBackMemory(ALLOCREQ *) { return nullptr; }
            void *BufferedStream_ConstructFromBuffer(STREAM *, int, void *, int) { return nullptr; }
            int BufferedFileStream_FOpenLocation(STREAM *, CFileLocation *) { return 0; }
            void BufferedFileStream_Destructor(STREAM *, int) {}
            }
            void CFileLocation::Clear() {}
            void BufferedFileStream::Refill() {}
            void BufferedFileStream::Close() {}
            alignas(16) char memory[0x100], room[sizeof(BLOT)];
            int main() {
                Arena *arena = (Arena *)&g_arenaBlotStream;
                InitArena(arena, sizeof memory, memory);
                PvAllocGlobalImpl__Fi(arena, sizeof memory);
                PrepareBlotMovie((BLOT *)room);
                printf("%%d", PvAllocGlobalImpl__Fi(arena, 0x10) == memory);
            }""" % (self.staged / "src" / "slotheap" / "PvAllocSlotheapClearImpl_file.cpp")), ["1"])

    def test_a_beacon_leaves_the_edges_of_the_faces_it_looked_at(self):
        self.assertEqual(self.run_unit("so-wr/UpdateBeaconHeight.cpp", """
            static GEOMSURF face;
            static GEOM shape, *shapes[] = {&shape};
            alignas(16) static char memory[0x40000];
            CM g_cm;
            CStackFrame::CStackFrame() {}
            CStackFrame::~CStackFrame() {}
            extern "C" {
            SW g_sw;
            QW g_2a2dc0;
            float g_dzBeaconSight;
            void *func_002564C0(void *holder) { return holder; }
            s128 PosLoWorld(LO *) { return (s128)VectorFromFloats3(100, 0, 0); }
            void *AllocateBackMemory(ALLOCREQ *) { return memory; }
            void BuildPlane(PLANE *, QW, QW, QW) {}
            void InitPlaneFromNormalPos(QW *, QW, QW) {}
            int func_0014F030(void *, BSPHOLDER *) { return 1; }
            void bevy_camera_follow_push_out(void *, QW, QW, void *, void *, int *count, GEOM ***found) { *count = 1; *found = shapes; }
            s32 bevy_physics_point_118d08(BSP *, BSP *, s32, QW *, s32 *, PLN ***end) {
                *(*end)++ = (PLN *)&face;
                face.grf |= 0x4000;
                return BSP_WALK_FACES;
            }
            }
            alignas(16) char room[sizeof(BEACON)];
            int main() {
                face.apedgeFirst[1] = (GEOMEDGE *)0x7f28deadbeef;
                face.grf = 1;
                g_cm.cplook.cActivate = 1;
                UpdateBeaconHeight((BEACON *)room);
                printf("%zx %x", (size_t)face.apedgeFirst[1], face.grf);
            }"""), ["7f28deadbeef", "1"])

    def test_an_animation_keeps_the_guard_states_from_32_on(self):
        self.objects = tempfile.TemporaryDirectory()
        self.addCleanup(self.objects.cleanup)
        states = [self.game_object(name) for name in ("GrfsgsFromRef.cpp", "GrfsgsFromAsgs.cpp", "GrfsgsFromSgs.cpp")]
        for unit, parameters, arguments in (("UseGuardAnimation.c", "void *, void *, void *, unsigned", "room, 0, 0, 0"),
                                            ("UseGuardAnimationImmediate.c", "void *, void *, void *, unsigned", "room, 0, 0, 0"),
                                            ("UseGuardDirAnimations.cpp", "void *, void *, int, int, int, int", "room, 0, 0, 0, 0, 0"),
                                            ("UseGuardDirAnimationsImmediate.cpp", "void *, void *, int, int, int, int", "room, 0, 0, 0, 0, 0"),
                                            ("UseGuardJumpAnimation.cpp", "void *, void *, int, float, float, float, float", "room, 0, 0, 0, 0, 0, 0"),
                                            ("UseGuardJumpAnimationImmediate.cpp", "void *, void *, int, float, float, float, float", "room, 0, 0, 0, 0, 0, 0")):
            with self.subTest(unit=unit):
                # the level names states 9, 33 and 46; the animation is looked up by the set of them
                program = """
                    #include <stdio.h>
                    #include <stdlib.h>
                    extern "C" {
                    void *RefSetArgArrayFromList(void *slot, void *, int, int, int *count, int *states) {
                        *count = 3; states[0] = 9; states[1] = 33; states[2] = 46;
                        return slot;
                    }
                    void CRef_Destruct(void *) {}
                    void *PguardanimEnsure(void *, unsigned long states) { printf("%%lx", states); exit(0); }
                    void %s(%s);
                    }
                    alignas(16) char room[0x4000];
                    int main() { %s(%s); }""" % (Path(unit).stem, parameters, Path(unit).stem, arguments)
                self.assertEqual(self.run_objects(program, [self.game_object(unit), *states]), "400200000200")

    def game_object(self, name):
        """A unit of step-rwm, compiled in its own language."""
        made = Path(self.objects.name) / (name + ".o")
        language = ["clang", "-std=gnu89"] if name.endswith(".c") else ["clang++", "-std=c++20"]
        done = subprocess.run([*language, "-w", "-c", "-I", str(self.staged / "include"), "-I", str(HOST),
                               str(self.staged / "src" / "step-rwm" / name), "-o", str(made)], capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr[:3000])
        return made

    def run_objects(self, program, objects):
        source, made = Path(self.objects.name) / "program.cpp", Path(self.objects.name) / "program"
        source.write_text(program)
        done = subprocess.run(["clang++", "-std=c++20", "-w", *self.LINK_ONLY_WHAT_IS_USED, str(source), *map(str, objects), "-o", str(made)],
                              capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr[:3000])
        return subprocess.run([str(made)], capture_output=True, text=True, check=True).stdout

    def test_a_zone_guard_looks_in_the_worlds_list_of_guards(self):
        # the unit declares the game's own memset, which is not the host's
        self.check(["sw.h", "../src/mpeg-memcard/mpeg_memcard_1ba0b8.cpp"], "&g_sw_dlStepguard == &g_sw.dlStepguard",
                   before='#include <string.h>\nextern "C" void *game_memset(void *, int, unsigned int);\n#define memset game_memset\n')

    def test_the_camera_policy_finds_whether_the_scene_asks_for_a_reset(self):
        self.check(["sly2.h", "cplcy.h", "seqnode.h"],
                   "__builtin_offsetof(SEQNODE, field_0x90) - __builtin_offsetof(SEQNODE, apvCamPose) == __builtin_offsetof(CPSOURCE, field_0xC)")

    def test_a_turret_reads_the_sticks_of_the_controller(self):
        self.check(["sly2.h", "tank.h", "joy.h"],
                   "__builtin_offsetof(JOYSTICKVIEW, xLeft) == __builtin_offsetof(JOY, xLeft)",
                   "__builtin_offsetof(JOYSTICKVIEW, yLeft) == __builtin_offsetof(JOY, yLeft)",
                   "__builtin_offsetof(JOYSTICKVIEW, xRight) == __builtin_offsetof(JOY, field_0x20)")

    def test_a_point_is_looked_for_in_the_graph_of_its_pathzone(self):
        self.assertEqual(self.run_unit("new_1c0920/FPosInPathzone.c", """
            #include "pathzone.h"
            static void *graph;
            void *PcgtPointInCgQuick(void *pcg, QW, s32) { graph = pcg; return nullptr; }
            alignas(16) char room[sizeof(PATHZONE)];
            int main() {
                FPosInPathzone(room, QW{}, 0);
                printf("%d", graph == &((PATHZONE *)room)->cg);
            }"""), ["1"])

    def test_water_hurts_who_falls_in_unless_the_level_says_otherwise(self):
        self.assertEqual(self.run_unit("break-mat/InitBrk_file.cpp", """
            extern "C" void InitSo(SO *) {}
            alignas(16) char room[sizeof(WATER)];
            int main() {
                GRFENTRY entry{};
                WATER *water = (WATER *)room;
                water->pgrfentry = &entry;
                InitBrk(water);
                printf("%d %d %d", water->fSound, water->damage, water->grftak);
            }"""), ["1", "-10", "8192"])

    def test_a_draw_environment_is_sent_from_any_address_the_program_has(self):
        """Linux loads the program where it likes: bits 28 to 30 of a pointer are all set in one start of eight."""
        self.assertEqual(self.run_unit("sdk/sceGsPutDrawEnv.cpp", """
            #include <initializer_list>
            #include <sys/mman.h>
            extern "C" {
            alignas(4096) char sly2_host_mmio[SLY2_HOST_MMIO_SIZE];
            unsigned sly2_host_dma_address(const void *pointer) { return 0x20010000u + (unsigned)((unsigned long)pointer & 0xFFFF); }
            }
            int main() {
                for (unsigned long base : {0x555510000000ul, 0x555570000000ul}) {
                    void *memory = mmap((void *)base, 0x10000, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANON | MAP_FIXED, -1, 0);
                    if (memory == MAP_FAILED) return 1;
                    EE_REGISTER(volatile unsigned, 0x1000A000) = 0;
                    sceGsPutDrawEnv((u64 *)((char *)memory + 0x1000));
                    printf("%x ", EE_REGISTER(volatile unsigned, 0x1000A010));
                }
            }"""), ["20011000", "20011000"])

    def test_water_finds_the_height_of_a_character_in_the_air(self):
        self.assertEqual(self.run_unit("break-mat/InitBrk_file.cpp", """
            static STEP *character;
            static float lowest, highest;
            extern "C" {
            QW g_2a2dc0, g_2a2dd0;
            s128 PosLoWorld(LO *) { return (s128)VectorFromFloats3(1, 2, -300); }
            int FIsBasicDerivedFrom(BASIC *, int cid) { return cid == 0x33; }
            void *CStackFrame_Construct(void *frame) { return frame; }
            void CStackFrame_Destructor(void *, int) {}
            void *AllocateBackMemory(ALLOCREQ *) { return character; }
            int CpartCollectAlo(SO *, int (*)(void *, GEOM *), void *, GEOM **) { return 0; }
            int ClsgClipEdgeToObjects(QW low, QW high, int, GEOM **, int, LSG *) { lowest = ((float *)&low)[2]; highest = ((float *)&high)[2]; return 0; }
            }
            alignas(16) char room[3][sizeof(STEP) + sizeof(WATER)];
            int main() {
                __builtin_memset(room[0], 0x6F, sizeof room[0]);
                character = (STEP *)room[0];
                OXA *record = (OXA *)room[1];
                record->aMax[2] = -200;
                character->poxa = record;
                character->psoSurface = nullptr;
                character->vecLocal.z = -75;
                UGetWaterSubmerged((WATER *)room[2], character, nullptr, nullptr);
                printf("%g %g ", lowest, highest);
                character->psoSurface = character;
                character->vecWorld.z = -350;
                UGetWaterSubmerged((WATER *)room[2], character, nullptr, nullptr);
                printf("%g", lowest);
            }"""), ["-375", "-200", "-350"])

    def test_a_guard_walks_round_an_obstacle(self):
        self.assertEqual(self.run_unit("new_1715f0/GoalFollowCrv_Update.cpp", """
            #include <stdlib.h>
            struct CONSTR { char room[16]; };
            CONSTR B_003DD020;
            static void SetState(GOALFOLLOWCRV *goal, int state) {
                static int changes;
                if (++changes > 8) { printf("endless"); exit(0); }
                goal->state = state;
            }
            extern "C" {
            s128 PosLoWorld(LO *) { return s128{}; }
            void Goal_Update(GOAL *) {}
            void GoalFollowCrv_Steer(GOALFOLLOWCRV *) {}
            float SDiffCrv(CRV *, float, float) { return 1000; }
            int func_001BD718(QW, PATHZONE *, void *, CRV *, float, int, OBSTACLE **, float *) { return 1; }
            void FindCrvClosestPointAll(CRV *, QW, CONSTR *, QW *, QW *, float *, float *) {}
            }
            alignas(16) char room[5][0x1000];
            int main() {
                void *functions[64];
                for (void *&function : functions) function = (void *)SetState;
                OBSTACLE *obstacle = (OBSTACLE *)room[0];
                GOALFOLLOWCRV *goal = (GOALFOLLOWCRV *)room[1];
                STEPGUARD *guard = (STEPGUARD *)room[2];
                *(void ***)goal = functions;
                obstacle->grfo = 1ull << 60;
                obstacle->members.ibDle = __builtin_offsetof(OBSTACLE, link);
                guard->pphys = (PHYS *)room[3];
                guard->pphys->plink = (LINK *)room[4];
                goal->pstep = guard;
                goal->pcrvLast = obstacle;
                goal->nearDist = goal->farDist = 1;
                GoalFollowCrv_Update(goal);
                printf("%d", goal->state);
            }"""), ["4"])

    def test_the_end_of_a_menu_animation_is_seen(self):
        self.assertEqual(self.run_unit("font-break/FSpritePaused.c", """
            #include "fbsprite.h"
            int main() {
                SPRITELABEL label{};
                SPRITEINST instance{};
                SPRITE sprite{};
                sprite.labels = &label;
                sprite.insts = &instance;
                label.dt = 1;
                printf("%d ", FSpritePaused((SPRITE218738 *)&sprite));
                label.dt = 0;
                instance.fPaused = 1;
                printf("%d", FSpritePaused((SPRITE218738 *)&sprite));
            }"""), ["0", "1"])

    def test_the_options_of_water_are_stored_where_water_is_read(self):
        self.assertIn("{g_vtableBrk, &g_offsets_WATER}", (self.staged / "src" / stage_sly2.CLASS_OFFSETS_FILE).read_text())

    def test_a_guard_asks_the_hiding_place_whether_it_hides_the_player(self):
        self.assertEqual(self.run_unit("new_154180/StaticInitSensorSight_file.cpp", """
            extern "C" {
            s128 PosLoWorld(LO *) { return s128{}; }
            QW *PmatLoWorld(void *) { static QW axis; return &axis; }
            int FIsBasicDerivedFrom(BASIC *object, int cid) { return *(int *)object == cid; }
            long sly2_host_option_offset(void *, int retail) { return retail == 0x190 ? __builtin_offsetof(ATTACHCRV, member) : __builtin_offsetof(ATTACHPT, member); }
            }
            alignas(16) char room[2][sizeof(JT) + sizeof(ATTACHCRV)];
            static void Ask(int cid, MEMBER *member) {
                JT *player = (JT *)room[0];
                *(int *)player = CID_JT;
                player->field_0x4D4 = (struct ATTACHEDOBJ *)room[1];
                player->field_0x1040 = 1;
                *(int *)room[1] = cid;
                int hidden = func_00154770(nullptr, player);
                *(int *)member->unknown_0x4 = 1;
                printf("%d %d ", hidden, func_00154770(nullptr, player));
                __builtin_memset(room[1], 0x6F, sizeof room[1]);
                *(int *)member->unknown_0x4 = 0;
            }
            int main() {
                __builtin_memset(room[1], 0x6F, sizeof room[1]);
                MEMBER *curve = &((ATTACHCRV *)room[1])->member, *point = &((ATTACHPT *)room[1])->member;
                *(int *)curve->unknown_0x4 = 0;
                Ask(0xC, curve);
                *(int *)point->unknown_0x4 = 0;
                Ask(0x22, point);
            }"""), ["1", "0", "1", "0"])


if __name__ == "__main__":
    unittest.main()
