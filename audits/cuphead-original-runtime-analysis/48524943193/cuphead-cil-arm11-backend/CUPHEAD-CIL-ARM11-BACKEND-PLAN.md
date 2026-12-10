# Cuphead CIL → ARM11 backend profile

- Method records: **104,513**
- Decoded bodies: **91,889**
- Cuphead game methods decoded: **34,282**
- Instructions: **2,079,739**
- Distinct opcodes: **187**

## First AOT tranche

| Accessor form | Count |
|---|---:|
| field_getter | 9,719 |
| field_setter | 2,413 |

## Instruction categories

| Category | Instructions |
|---|---:|
| stack_and_types | 1,167,265 |
| memory | 328,551 |
| call | 322,253 |
| control_flow | 179,041 |
| arithmetic | 52,265 |
| requires_backend_review | 30,364 |

## Highest-frequency calls

| Target | Calls |
|---|---:|
| `AbstractMonoBehaviour::get_transform` | 5,771 |
| `System.Object::.ctor` | 5,044 |
| `UnityEngine.Transform::get_position` | 4,563 |
| `::.ctor` | 4,090 |
| `::Add` | 3,420 |
| `System.String::Concat` | 3,191 |
| `System.NotSupportedException::.ctor` | 3,142 |
| `AbstractMonoBehaviour::get_animator` | 3,067 |
| `MinMax::.ctor` | 2,943 |
| `::get_Item` | 2,799 |
| `System.Type::GetTypeFromHandle` | 2,641 |
| `UnityEngine.MonoBehaviour::StartCoroutine` | 2,525 |
| `System.ArgumentNullException::.ctor` | 2,389 |
| `GetComponent` | 2,243 |
| `::get_Count` | 2,038 |
| `System.String::op_Equality` | 1,971 |
| `System.IDisposable::Dispose` | 1,891 |
| `UnityEngine.Vector2::op_Implicit` | 1,831 |
| `System.String::get_Length` | 1,795 |
| `::get_CurrentState` | 1,674 |
| `System.ArgumentException::.ctor` | 1,597 |
| `AudioManager::Play` | 1,559 |
| `CupheadTime::WaitForSeconds` | 1,543 |
| `System.String::get_Chars` | 1,521 |
| `UnityEngine.Object::op_Equality` | 1,496 |
| `System.Text.StringBuilder::Append` | 1,432 |
| `UnityEngine.Component::get_gameObject` | 1,408 |
| `UnityEngine.Object::op_Inequality` | 1,404 |
| `UnityEngine.Transform::set_position` | 1,361 |
| `UnityEngine.Component::get_transform` | 1,319 |
| `UnityEngine.Vector3::.ctor` | 1,297 |
| `System.ArgumentOutOfRangeException::.ctor` | 1,161 |
| `UnityEngine.Vector2::.ctor` | 1,114 |
| `SoundEmitter::Add` | 1,087 |
| `Entity::get_properties` | 1,084 |
| `System.Collections.IEnumerator::MoveNext` | 1,057 |
| `System.NotImplementedException::.ctor` | 1,016 |
| `UnityEngine.Vector3::op_Multiply` | 1,005 |
| `UnityEngine.Random::Range` | 973 |
| `UnityEngine.Animator::Play` | 953 |
| `CupheadTime::get_Delta` | 952 |
| `DeltaObject::op_Implicit` | 949 |
| `UnityEngine.Animator::SetTrigger` | 943 |
| `UnityEngine.GameObject::SetActive` | 895 |
| `UnityEngine.Vector3::op_Addition` | 838 |
| `Locale::GetText` | 837 |
| `UnityEngine.Behaviour::set_enabled` | 818 |
| `::GetEnumerator` | 777 |
| `System.String::op_Inequality` | 776 |
| `System.InvalidOperationException::.ctor` | 752 |

## Backend constraints

- The CIL dump contains decoded instructions and symbolic metadata tokens, not a runnable CLR runtime.
- Method bodies with exception handlers, generics, virtual dispatch, delegates, iterators and managed object semantics require explicit runtime support.
- UnityEngine and Rewired calls must be routed to native compatibility services; unknown calls must fail closed rather than silently no-op.
- Simple field accessors are identified as a low-risk first AOT tranche, but need field layout and signature metadata before native emission.
