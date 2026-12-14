# Cuphead 3DS — mapa de dependências

- Registros de métodos lidos: **104,513**
- GameObjects: **21,183**
- MonoBehaviours: **14,098**
- Nomes MonoScript relacionados a classes gerenciadas: **1,771**

## Classes prioritárias

| Classe | Assembly | Métodos declarados | IL extraído | Chamadas recebidas | Chamadas emitidas |
|---|---|---:|---:|---:|---:|
| LevelPlayerMotor | Assembly-CSharp.dll | 115 | 116 | 316 | 724 |
| LevelPlayerController | Assembly-CSharp.dll | 25 | 25 | 172 | 152 |
| LevelPlayerWeaponManager | Assembly-CSharp.dll | 66 | 66 | 65 | 372 |
| LevelPlayerParryController | Assembly-CSharp.dll | 16 | 16 | 6 | 22 |
| LevelPlayerAnimationController | Assembly-CSharp.dll | 87 | 87 | 149 | 1024 |
| PlayerInput | Assembly-CSharp.dll | 13 | 13 | 49 | 37 |
| PlayerDamageReceiver | Assembly-CSharp.dll | 12 | 12 | 18 | 37 |
| PlayerStatsManager | Assembly-CSharp.dll | 109 | 109 | 313 | 477 |
| MapPlayerController | Assembly-CSharp.dll | 51 | 51 | 56 | 111 |
| MapLevelLoader | Assembly-CSharp.dll | 6 | 6 | 12 | 116 |
| PlayerData | Assembly-CSharp.dll | 85 | 91 | 177 | 230 |
| LevelPauseGUI | Assembly-CSharp.dll | 42 | 43 | 36 | 188 |

## Sistemas identificados

### boss_logic
- Classes gerenciadas: 25
- Métodos com IL: 182
  - <AddBossInTower>c__AnonStorey8
  - <SetKingDiceBosses>c__AnonStoreyA
  - <bossDeath_cr>c__Iterator5
  - <move_bosses_cr>c__Iterator1
  - <pickminibosses_cr>c__Iterator1
  - <startMiniBoss_cr>c__Iterator0
  - <start_mini_boss_cr>c__Iterator2
  - <update_current_boss_cr>c__Iterator0
  - BaronessLevelMiniBossBase
  - Boss
  - BossPossibility
  - BossesPropertises
  - ChessBOldBLevelBoss
  - CurrentBoss
  - DLCPreLastBossCutscene
  - DicePalaceBoozeLevelBossBase
  - LevelBossDeathExploder
  - OnBossDamagedHandler
  - PlayersStatsBossesHub
  - RumRunnersLevelMobBoss
  - RumRunnersLevelMobBossProjectile
  - TrainLevelEngineBoss
  - TrainLevelEngineBossDropperProjectile
  - TrainLevelEngineBossFireProjectile
  - TrainLevelEngineBossTail

### enemy_logic
- Classes gerenciadas: 130
- Métodos com IL: 1138
  - <spawnBackshotEnemy_cr>c__Iterator8
  - <spawnEnemy_cr>c__IteratorF
  - AbstractPlatformingLevelEnemy
  - AbstractProjectile
  - AirshipStorkLevelProjectile
  - BackshotEnemy
  - BaronessLevelBaronessProjectile
  - BaronessLevelFollowingProjectile
  - BaronessLevelGumballProjectile
  - BasicDamagableProjectile
  - BasicProjectile
  - BasicSineProjectile
  - BasicUprightProjectile
  - BeeLevelQueenSpitProjectile
  - BouncingProjectile
  - CircusPlatformingLevelCannonProjectile
  - CircusPlatformingLevelHotdogProjectile
  - ClownLevelEnemy
  - DevilLevelHandProjectile
  - DevilLevelPitchforkBouncingProjectile
  - DevilLevelPitchforkJumpingProjectile
  - DevilLevelPitchforkOrbitingProjectile
  - DevilLevelPitchforkRingProjectile
  - DevilLevelPitchforkSpinnerProjectile
  - DevilLevelPitchforkWheelProjectile
  - DevilLevelSplitDevilProjectile
  - DicePalaceFlyingMemoryLevelSpiralProjectile
  - Enemy
  - EnemyDatabase
  - EnemyID
  - EnemyPlants
  - EnemyProperties
  - FlowerLevelEnemySeed
  - FlowerLevelPollenProjectile
  - FlyingBirdHeartProjectile
  - FlyingBirdLevelEnemy
  - FlyingBirdLevelEnemyProjectile
  - FlyingBirdLevelHeartProjectile
  - FlyingBirdLevelNursePillProjectile
  - FlyingBlimpLevelArrowProjectile
  - FlyingBlimpLevelEnemy
  - FlyingBlimpLevelEnemyDeathPart
  - FlyingBlimpLevelEnemyProjectile
  - FlyingBlimpLevelShootProjectile
  - FlyingCowboyLevelBirdProjectile
  - FlyingCowboyLevelBounceProjectile
  - FlyingCowboyLevelShotgunProjectile
  - FlyingGenieLevelHelixProjectile
  - FlyingGenieLevelPuppetProjectile
  - FlyingMermaidLevelFishSpreadProjectile
  - FlyingMermaidLevelHomingProjectile
  - FlyingMermaidLevelTurtleSpiralProjectile
  - FlyingMermaidLevelYellProjectile
  - ForestPlatformingLevelLobberProjectile
  - ForestPlatformingLevelMushroomProjectile
  - FunhousePlatformingLevelCannonProjectile
  - FunhousePlatformingLevelJackinBoxProjectile
  - FunhousePlatformingLevelTubaProjectile
  - GraveyardLevelSplitDevilProjectile
  - HarbourPlatformingLevelOctoProjectile

### level_flow
- Classes gerenciadas: 26
- Métodos com IL: 484
  - ChessBOldBLevelGameManager
  - ChessKnightLevelLightningController
  - ClownLevelAnimationManager
  - DicePalaceFlyingMemoryLevelGameManager
  - DicePalaceMainLevelGameManager
  - DragonLevelPlatformManager
  - FlyingMermaidLevelSplashManager
  - LevelPlayerAnimationController
  - LevelPlayerColliderManager
  - LevelPlayerController
  - LevelPlayerParryController
  - LevelPlayerWeaponManager
  - MapDiceGateSceneLoader
  - MapDicePalaceSceneLoader
  - MapLevelLoader
  - MapSceneLoader
  - MouseLevelSawBladeManager
  - OldManLevelBeardController
  - OldManLevelBubbleController
  - OldManLevelPlatformManager
  - PlayerLevelDataManager
  - SceneLoader
  - SnowCultLevelPlatformManager
  - TowerOfPowerLevelGameManager
  - TrainLevelLollipopGhoulsManager
  - UnityEngine.SceneManagement.SceneManager

### player_core
- Classes gerenciadas: 8
- Métodos com IL: 444
  - LevelPlayerAnimationController
  - LevelPlayerController
  - LevelPlayerMotor
  - LevelPlayerParryController
  - LevelPlayerWeaponManager
  - PlayerDamageReceiver
  - PlayerInput
  - PlayerStatsManager

### world_map
- Classes gerenciadas: 11
- Métodos com IL: 116
  - MapBakeryLoader
  - MapDataManager
  - MapDiceGateSceneLoader
  - MapDicePalaceSceneLoader
  - MapLevelLoader
  - MapPlayerAnimationController
  - MapPlayerController
  - MapPlayerLadderManager
  - MapSceneLoader
  - MapShopLoader
  - MapTutorialLoader

### animation_vfx
- Classes gerenciadas: 11
- Métodos com IL: 275
  - ArcadePlayerAnimationController
  - CameraAnimationController
  - ClownLevelAnimationManager
  - LevelPlayerAnimationController
  - MapPlayerAnimationController
  - Mono.Xml.Schema.XsdParticleStateManager
  - PlanePlayerAnimationController
  - PlatformingLevelEnemyAnimationHandler
  - PlayerScreenEffectController
  - UnityEngine.AnimatorOverrideController
  - UnityEngine.RuntimeAnimatorController

### audio
- Classes gerenciadas: 5
- Métodos com IL: 133
  - AudioConfigurationChangeHandler
  - AudioManager
  - AudioNoiseHandler
  - PlanePlayerAudioController
  - UnityEngine.AudioExtensionManager

### input
- Classes gerenciadas: 7
- Métodos com IL: 81
  - PlayerInput
  - Rewired.HardwareJoystickMap_InputManager
  - Rewired.InputManager
  - Rewired.InputManagers.CustomInputManager
  - Rewired.PlatformInputManager
  - Rewired.Platforms.Switch.NintendoSwitchInputManager
  - Rewired.Utils.Interfaces.IExternalInputManager

### pause_ui
- Classes gerenciadas: 3
- Métodos com IL: 97
  - AbstractPauseGUI
  - CutscenePauseGUI
  - LevelPauseGUI

### physics_collision
- Classes gerenciadas: 66
- Métodos com IL: 1148
  - <checkCollisions_cr>c__Iterator1
  - <colliderCoolDown_cr>c__Iterator2
  - <collider_cr>c__Iterator0
  - <collider_cr>c__Iterator4
  - <collider_off_cr>c__Iterator1
  - <disableCollider_cr>c__Iterator2
  - <disable_collision_cr>c__Iterator6
  - <postHitToggleCollider_cr>c__Iterator1
  - <turnOnCollider_cr>c__Iterator0
  - <turn_off_collider_cr>c__Iterator0
  - ArcadePlayerColliderManager
  - ColliderProperties
  - ColliderPropertiesGroup
  - ColliderType
  - CollisionChild
  - CollisionModule
  - CollisionPhase
  - CollisionProperties
  - DamageReceiver
  - DamageReceiverChild
  - LevelPlayerColliderManager
  - LevelPlayerWeaponFiringHitbox
  - MapCastleZoneCollider
  - MapCastleZoneCollision
  - OnCollisionHandler
  - PlanePlayerColliderManager
  - PlayerDamageReceiver
  - PolygonColliderUpdater
  - SnowCultLevelWhaleCollision
  - UnityEngine.BoxCollider
  - UnityEngine.BoxCollider2D
  - UnityEngine.CapsuleCollider
  - UnityEngine.CapsuleCollider2D
  - UnityEngine.CircleCollider2D
  - UnityEngine.ClothSphereColliderPair
  - UnityEngine.Collider
  - UnityEngine.Collider2D
  - UnityEngine.ColliderDistance2D
  - UnityEngine.ColliderErrorState2D
  - UnityEngine.Collision
  - UnityEngine.Collision2D
  - UnityEngine.CollisionDetectionMode
  - UnityEngine.CollisionDetectionMode2D
  - UnityEngine.CollisionFlags
  - UnityEngine.CompositeCollider2D
  - UnityEngine.ControllerColliderHit
  - UnityEngine.EdgeCollider2D
  - UnityEngine.EventSystems.Physics2DRaycaster
  - UnityEngine.EventSystems.PhysicsRaycaster
  - UnityEngine.MeshCollider
  - UnityEngine.MeshColliderCookingOptions
  - UnityEngine.ParticleCollisionEvent
  - UnityEngine.ParticlePhysicsExtensions
  - UnityEngine.ParticleSystemCollisionMode
  - UnityEngine.ParticleSystemCollisionQuality
  - UnityEngine.ParticleSystemCollisionType
  - UnityEngine.Physics
  - UnityEngine.Physics2D
  - UnityEngine.PhysicsMaterial2D
  - UnityEngine.PhysicsUpdateBehaviour2D

### save_progression
- Classes gerenciadas: 11
- Métodos com IL: 139
  - PlayerData
  - Rewired.CalibrationMapSaveData
  - Rewired.ControllerMapSaveData
  - Rewired.CustomControllerMapSaveData
  - Rewired.JoystickCalibrationMapSaveData
  - Rewired.JoystickMapSaveData
  - Rewired.KeyboardMapSaveData
  - Rewired.MouseMapSaveData
  - Rewired.PlayerSaveData
  - SavedControllerMapData
  - UnityEngine.Experimental.UIElements.SavePersistentViewData

## Dependências diretas das classes prioritárias

| Origem | Destino | Chamadas IL |
|---|---|---:|
| PlayerStatsManager | PlayerStatsManager | 233 |
| LevelPlayerMotor | LevelPlayerMotor | 184 |
| LevelPlayerAnimationController | AbstractLevelPlayerComponent | 172 |
| LevelPlayerAnimationController | LevelPlayerAnimationController | 144 |
| LevelPlayerAnimationController | LevelPlayerController | 91 |
| LevelPlayerAnimationController | AbstractPlayerController | 82 |
| PlayerData | PlayerData | 79 |
| LevelPlayerAnimationController | LevelPlayerMotor | 79 |
| LevelPlayerMotor | AbstractLevelPlayerComponent | 75 |
| LevelPlayerWeaponManager | AbstractLevelPlayerComponent | 62 |
| LevelPlayerAnimationController | AbstractMonoBehaviour | 61 |
| LevelPlayerMotor | AbstractPlayerController | 54 |
| PlayerStatsManager | Level | 49 |
| LevelPlayerMotor | AbstractMonoBehaviour | 42 |
| LevelPlayerAnimationController | UnityEngine.Animator | 40 |
| LevelPlayerWeaponManager | LevelPlayerWeaponManager | 39 |
| MapPlayerController | MapPlayerController | 38 |
| LevelPlayerMotor | VelocityManager | 38 |
| LevelPlayerController | AbstractPlayerController | 36 |
| PlayerStatsManager | AbstractPlayerComponent | 35 |
| LevelPlayerAnimationController | UnityEngine.Renderer | 33 |
| PlayerData | PlayerInventories | 32 |
| LevelPauseGUI | LevelPauseGUI | 32 |
| LevelPlayerMotor | UnityEngine.Transform | 31 |
| LevelPlayerAnimationController | UnityEngine.Transform | 30 |
| LevelPlayerWeaponManager | AbstractPlayerController | 30 |
| LevelPauseGUI | AbstractPauseGUI | 28 |
| LevelPlayerAnimationController | Trilean | 28 |
| LevelPlayerWeaponManager | LevelPlayerController | 28 |
| LevelPlayerWeaponManager | LevelPlayerMotor | 27 |
| PlayerStatsManager | AbstractPlayerController | 27 |
| LevelPlayerMotor | UnityEngine.Vector2 | 25 |
| LevelPlayerAnimationController | PlayerStatsManager | 24 |
| LevelPauseGUI | Level | 22 |
| LevelPlayerController | LevelPlayerController | 22 |
| LevelPlayerAnimationController | Level | 21 |
| LevelPlayerWeaponManager | UnityEngine.Transform | 19 |
| LevelPlayerAnimationController | UnityEngine.SpriteRenderer | 18 |
| LevelPlayerMotor | System.Action | 18 |
| LevelPlayerWeaponManager | System.Delegate | 18 |
| LevelPlayerAnimationController | System.String | 17 |
| LevelPlayerMotor | LevelPlayerController | 17 |
| LevelPlayerAnimationController | AudioManager | 16 |
| LevelPlayerMotor | System.Delegate | 16 |
| PlayerData | PlayerInventory | 15 |
| LevelPlayerMotor | LevelPlayerColliderManager | 15 |
| LevelPlayerMotor | PlayerInput | 15 |
| LevelPlayerAnimationController | System.Action | 14 |
| LevelPlayerController | LevelPlayerMotor | 14 |
| LevelPlayerMotor | Trilean | 14 |
| LevelPlayerMotor | CupheadTime | 14 |
| LevelPlayerMotor | UnityEngine.Object | 14 |
| LevelPlayerWeaponManager | Trilean | 14 |
| PlayerStatsManager | System.Delegate | 14 |
| PlayerData | PlayerStats | 13 |
| MapLevelLoader | System.Action | 13 |
| LevelPlayerAnimationController | UnityEngine.Component | 13 |
| LevelPlayerWeaponManager | System.Action | 13 |
| LevelPlayerWeaponManager | PlayerStatsManager | 13 |
| LevelPauseGUI | PlayerManager | 12 |
| MapLevelLoader | MapLevelLoader | 12 |
| MapLevelLoader | AbstractMapSceneStartUI | 12 |
| MapPlayerController | System.Delegate | 12 |
| LevelPlayerMotor | UnityEngine.RaycastHit2D | 12 |
| PlayerData | PlayerCoinManager | 11 |
| LevelPlayerAnimationController | SceneLoader | 11 |
| LevelPlayerAnimationController | Effect | 11 |
| LevelPlayerMotor | PlayerStatsManager | 11 |
| LevelPlayerMotor | Level | 11 |
| LevelPlayerMotor | Rewired.Player | 11 |
| PlayerDamageReceiver | PlayerDamageReceiver | 11 |
| PlayerData | OnlineManager | 10 |
| LevelPauseGUI | UnityEngine.Object | 10 |
| MapLevelLoader | PlayerData | 10 |
| LevelPlayerAnimationController | LevelPlayerWeaponManager | 10 |
| LevelPlayerAnimationController | UnityEngine.GameObject | 10 |
| LevelPlayerWeaponManager | PlayerData | 10 |
| PlayerStatsManager | PlayerData | 10 |
| MapLevelLoader | UnityEngine.Vector2 | 9 |
| LevelPlayerMotor | LevelPlayerWeaponManager | 9 |
| LevelPlayerWeaponManager | TransformExtensions | 9 |
| PlayerDamageReceiver | AbstractPlayerController | 9 |
| PlayerStatsManager | UnityEngine.Object | 9 |
| PlayerStatsManager | System.Action | 9 |
| LevelPlayerAnimationController | UnityEngine.MonoBehaviour | 8 |
| LevelPlayerAnimationController | UnityEngine.Vector3 | 8 |
| LevelPlayerController | AbstractMonoBehaviour | 8 |
| LevelPlayerController | PlayerStatsManager | 8 |
| LevelPlayerMotor | Trilean2 | 8 |
| LevelPlayerMotor | PlatformManager | 8 |
| LevelPlayerWeaponManager | WeaponPrefabs | 8 |
| PlayerStatsManager | OnlineManager | 8 |
| PlayerData | Dialoguer | 7 |
| MapLevelLoader | MapDifficultySelectStartUI | 7 |
| MapLevelLoader | System.String | 7 |
| MapLevelLoader | MapConfirmStartUI | 7 |
| MapLevelLoader | MapBasicStartUI | 7 |
| LevelPlayerAnimationController | System.Object | 7 |
| LevelPlayerAnimationController | UnityEngine.Behaviour | 7 |
| LevelPlayerController | UnityEngine.Vector3 | 7 |
| LevelPlayerController | PlayerDeathEffect | 7 |
| LevelPlayerMotor | DashManager | 7 |
| LevelPlayerWeaponManager | AbstractMonoBehaviour | 7 |
| LevelPlayerWeaponManager | PlayerInput | 7 |
| LevelPlayerWeaponManager | Rewired.Player | 7 |
| PlayerInput | PlayerInput | 7 |
| PlayerData | Debug | 6 |
| PlayerData | PlayerStat | 6 |
| PlayerData | LevelCoinIds | 6 |
| MapPlayerController | Map | 6 |
| MapPlayerController | UnityEngine.Object | 6 |
| MapPlayerController | System.Action | 6 |
| LevelPlayerAnimationController | PlayerInput | 6 |
| LevelPlayerAnimationController | UnityEngine.Random | 6 |
| LevelPlayerController | UnityEngine.Object | 6 |
| LevelPlayerController | UnityEngine.Transform | 6 |
| LevelPlayerMotor | TransformExtensions | 6 |
| LevelPlayerWeaponManager | UnityEngine.Vector2 | 6 |
| LevelPlayerWeaponManager | Level | 6 |
| LevelPlayerWeaponManager | UnityEngine.GameObject | 6 |
| LevelPlayerWeaponManager | UnityEngine.Object | 6 |
| PlayerInput | UnityEngine.Vector2 | 6 |
| PlayerStatsManager | CharmCurse | 6 |
| PlayerData | OnlineInterface | 5 |
| LevelPauseGUI | UnityEngine.Component | 5 |
| LevelPauseGUI | UnityEngine.GameObject | 5 |
| LevelPauseGUI | PlatformHelper | 5 |
| LevelPauseGUI | SettingsData | 5 |
| MapPlayerController | UnityEngine.Component | 5 |
| LevelPlayerAnimationController | UnityEngine.Object | 5 |
| LevelPlayerController | Level | 5 |
| LevelPlayerController | LevelPlayerWeaponManager | 5 |
| LevelPlayerMotor | BoundsManager | 5 |
| LevelPlayerMotor | UnityEngine.Mathf | 5 |
| LevelPlayerMotor | UnityEngine.MonoBehaviour | 5 |
| LevelPlayerWeaponManager | PlayerLoadouts | 5 |
| LevelPlayerWeaponManager | AbstractLevelWeapon | 5 |
| PlayerDamageReceiver | DamageReceiver | 5 |
| PlayerDamageReceiver | PlayerStatsManager | 5 |
| PlayerInput | Rewired.Player | 5 |
| PlayerStatsManager | UnityEngine.MonoBehaviour | 5 |
| PlayerStatsManager | DamageInfo | 5 |
| PlayerData | System.String | 4 |
| PlayerData | MapEventNotification | 4 |
| LevelPauseGUI | System.Delegate | 4 |
| LevelPauseGUI | SceneLoader | 4 |
| LevelPauseGUI | Localization | 4 |
| LevelPauseGUI | UnityEngine.UI.Graphic | 4 |
| LevelPauseGUI | CupheadLevelCamera | 4 |
| LevelPauseGUI | AbstractCupheadGameCamera | 4 |
| LevelPauseGUI | Dialoguer | 4 |
| LevelPauseGUI | UnityEngine.MonoBehaviour | 4 |
| MapLevelLoader | AbstractMapInteractiveEntity | 4 |
| MapLevelLoader | AbstractMonoBehaviour | 4 |
| LevelPlayerAnimationController | MinMax | 4 |
| LevelPlayerAnimationController | TransformExtensions | 4 |
| LevelPlayerController | UnityEngine.Behaviour | 4 |
| LevelPlayerController | OnReviveHandler | 4 |
| LevelPlayerMotor | UnityEngine.Gizmos | 4 |
| LevelPlayerMotor | UnityEngine.Component | 4 |
| LevelPlayerParryController | System.Delegate | 4 |
| LevelPlayerParryController | LevelPlayerParryController | 4 |
| LevelPlayerWeaponManager | UnityEngine.Vector3 | 4 |
| PlayerStatsManager | PlanePlayerController | 4 |
| PlayerStatsManager | OnlineInterface | 4 |
| PlayerStatsManager | EventManager | 4 |
| PlayerStatsManager | CupheadTime | 4 |
| PlayerData | MapDataManager | 3 |
| PlayerData | UnityEngine.Mathf | 3 |
| PlayerData | PlayerDataInitHandler | 3 |
| PlayerData | System.IDisposable | 3 |
| PlayerData | System.Runtime.CompilerServices.RuntimeHelpers | 3 |
| LevelPauseGUI | OptionsGUI | 3 |
| LevelPauseGUI | AchievementsGUI | 3 |
| LevelPauseGUI | RestartTowerConfirmGUI | 3 |
| MapLevelLoader | DLCManager | 3 |
| MapLevelLoader | UnityEngine.Transform | 3 |
| MapLevelLoader | System.Object | 3 |
| MapPlayerController | AbstractMapSceneStartUI | 3 |
| MapPlayerController | MapEventNotification | 3 |
| MapPlayerController | MapPlayerAnimationController | 3 |
| LevelPlayerAnimationController | AbstractPlayerComponent | 3 |
| LevelPlayerAnimationController | LevelPlayerChaliceIntroAnimation | 3 |
| LevelPlayerController | UnityEngine.Vector2 | 3 |
| LevelPlayerMotor | LevelPlayerAnimationController | 3 |
| LevelPlayerMotor | UnityEngine.Physics2D | 3 |
| LevelPlayerMotor | UnityEngine.Color | 3 |
| LevelPlayerMotor | System.Math | 3 |
| LevelPlayerMotor | LevelPlatform | 3 |
| LevelPlayerMotor | AudioManager | 3 |
| LevelPlayerParryController | AbstractLevelPlayerComponent | 3 |
| LevelPlayerParryController | System.Action | 3 |
| LevelPlayerWeaponManager | AbstractPausableComponent | 3 |
| LevelPlayerWeaponManager | SuperPrefabs | 3 |
| LevelPlayerWeaponManager | Effect | 3 |
| PlayerDamageReceiver | DamageInfo | 3 |
| PlayerInput | Level | 3 |
| PlayerInput | UnityEngine.Transform | 3 |
| PlayerInput | UnityEngine.Quaternion | 3 |
| PlayerStatsManager | LevelPlayerController | 3 |
| PlayerStatsManager | PlayersStatsBossesHub | 3 |
| PlayerStatsManager | AudioManager | 3 |
| PlayerData | PlayerLevelDataManager | 2 |
| PlayerData | LoadCloudDataHandler | 2 |
| PlayerData | UnityEngine.JsonUtility | 2 |
| PlayerData | SaveCloudDataHandler | 2 |
| PlayerData | AudioManager | 2 |
| LevelPauseGUI | UnityEngine.Mathf | 2 |
| LevelPauseGUI | LanguageChanged | 2 |
| LevelPauseGUI | CupheadMapCamera | 2 |
| LevelPauseGUI | System.Action | 2 |
| LevelPauseGUI | DicePalaceMainLevelGameInfo | 2 |
| LevelPauseGUI | LocalizationHelper | 2 |
| LevelPauseGUI | UnityEngine.UI.Text | 2 |
| MapLevelLoader | MapEventNotification | 2 |
| MapLevelLoader | PlayerManager | 2 |
| MapLevelLoader | AudioManager | 2 |
| MapLevelLoader | Map | 2 |
| MapLevelLoader | AudioNoiseHandler | 2 |
| MapLevelLoader | SceneLoader | 2 |
| MapPlayerController | MapSprite | 2 |
| MapPlayerController | AbstractMonoBehaviour | 2 |
| MapPlayerController | UnityEngine.Transform | 2 |
| MapPlayerController | UnityEngine.LayerMask | 2 |
| MapPlayerController | PlayerData | 2 |
| MapPlayerController | AudioManager | 2 |
| LevelPlayerAnimationController | LevelPauseGUI | 2 |
| LevelPlayerAnimationController | SettingsData | 2 |
| LevelPlayerAnimationController | CupheadTime | 2 |
| LevelPlayerAnimationController | DeltaObject | 2 |
| LevelPlayerAnimationController | Rand | 2 |
| LevelPlayerAnimationController | PlayerDamageReceiver | 2 |
| LevelPlayerAnimationController | LevelPlayerParryAnimator | 2 |
| LevelPlayerAnimationController | PlayerData | 2 |
| LevelPlayerAnimationController | SoundEmitter | 2 |
| LevelPlayerController | UnityEngine.Collider2D | 2 |
| LevelPlayerController | PlayerDamageReceiver | 2 |
| LevelPlayerController | AudioManager | 2 |
| LevelPlayerMotor | DirectionManager | 2 |
| LevelPlayerMotor | OnlineManager | 2 |
| LevelPlayerMotor | UnityEngine.Vector3 | 2 |
| LevelPlayerMotor | EaseUtils | 2 |
| LevelPlayerParryController | LevelPlayerController | 2 |
| LevelPlayerParryController | LevelPlayerMotor | 2 |
| LevelPlayerWeaponManager | ExState | 2 |
| LevelPlayerWeaponManager | UnityEngine.Random | 2 |
| LevelPlayerWeaponManager | AbstractPlayerSuper | 2 |
| PlayerInput | AbstractMonoBehaviour | 2 |
| PlayerInput | UnityEngine.Object | 2 |
| PlayerStatsManager | DamageReceiver | 2 |
| PlayerStatsManager | LevelPlayerMotor | 2 |
| PlayerStatsManager | PlanePlayerAnimationController | 2 |
| PlayerStatsManager | OnWeaponChangeHandler | 2 |
| PlayerStatsManager | LevelPlayerWeaponManager | 2 |
| PlayerStatsManager | OnStoneHandler | 2 |
| PlayerStatsManager | UnityEngine.Mathf | 2 |
| PlayerStatsManager | OnPlayerDeathHandler | 2 |
| PlayerStatsManager | Trilean | 2 |
| PlayerStatsManager | DeltaObject | 2 |
| PlayerData | PlayerLoadouts | 1 |
| PlayerData | System.Object | 1 |
| PlayerData | UnityEngine.Random | 1 |
| PlayerData | InitializeCloudStoreHandler | 1 |
| PlayerData | System.Exception | 1 |
| PlayerData | LevelAndCoins | 1 |
| PlayerData | DLCManager | 1 |
| LevelPauseGUI | PauseManager | 1 |
| LevelPauseGUI | UnityEngine.Time | 1 |
| LevelPauseGUI | TranslationElement | 1 |
| LevelPauseGUI | UnityEngine.Application | 1 |
| LevelPauseGUI | <in_options_cr>c__Iterator0 | 1 |
| LevelPauseGUI | <in_restarttowerconfirm_cr>c__Iterator1 | 1 |
| LevelPauseGUI | <in_achievements_cr>c__Iterator2 | 1 |
| LevelPauseGUI | System.String | 1 |
| LevelPauseGUI | <changeRotationToggleLanguage_cr>c__Iterator3 | 1 |
| MapLevelLoader | PlatformHelper | 1 |
| MapLevelLoader | System.Delegate | 1 |
| MapLevelLoader | Properties | 1 |
| MapPlayerController | MapDifficultySelectStartUI | 1 |
| MapPlayerController | MapConfirmStartUI | 1 |
| MapPlayerController | MapBasicStartUI | 1 |
| MapPlayerController | SceneLoader | 1 |
| MapPlayerController | MapPlayerMotor | 1 |
| MapPlayerController | System.String | 1 |
| MapPlayerController | AbstractPausableComponent | 1 |
| MapPlayerController | System.Object | 1 |
| MapPlayerController | PlayerInput | 1 |
| MapPlayerController | UnityEngine.Vector2 | 1 |
| MapPlayerController | UnityEngine.MonoBehaviour | 1 |
| MapPlayerController | UnityEngine.Vector3 | 1 |
| MapPlayerController | LadderEnterEventHandler | 1 |
| MapPlayerController | LadderExitEventHandler | 1 |
| MapPlayerController | <joined_cr>c__Iterator0 | 1 |
| MapPlayerController | UnityEngine.Renderer | 1 |
| MapPlayerController | UnityEngine.GameObject | 1 |
| LevelPlayerAnimationController | Trilean2 | 1 |
| LevelPlayerAnimationController | OnDamageTakenHandler | 1 |
| LevelPlayerAnimationController | DamageReceiver | 1 |
| LevelPlayerAnimationController | PlayerRecolorHandler | 1 |
| LevelPlayerAnimationController | CharmCurse | 1 |

## Limitações
- As chamadas são reconstruídas de operandos CIL decodificados; tokens não resolvidos, reflexão e despacho dinâmico podem faltar.
- Correspondências MonoScript por nome são evidência, não prova de vínculo de cada instância MonoBehaviour.
- Este relatório mapeia dependências; não converte CIL em código nativo nem comprova comportamento em execução.
- Prefabs e referências de cena continuam limitados por erros de parsing e PPtr externos não resolvidos na auditoria de origem.

## Ordem recomendada de implementação

1. Ligar o grafo real do jogador: controller, motor, animação, armas, parry, input, dano e stats.
2. Implementar simulação determinística do jogador e contratos de colisão antes dos efeitos visuais.
3. Implementar projéteis, armas, super meter, dano, morte e respawn.
4. Reconstruir carregamento de fases, hierarquia de objetos e PPtr externos.
5. Implementar estados de inimigos e chefes após estabilizar jogador/física.
6. Implementar mapa, salvamento, pausa, menus, áudio, animações e VFX.
7. Integrar runtime nativo 3DS e validar no Azahar e hardware; relatórios de assets não provam jogabilidade.
