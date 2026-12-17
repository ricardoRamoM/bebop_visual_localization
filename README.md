# Bebop Visual Localization

Sistema ROS para la teleoperación manual de un **Parrot Bebop 2** y la estimación visual de la pose de su cámara frontal mediante aprendizaje profundo (MapNet).

El proyecto integra el video monocular del dron, su telemetría nativa y un modelo de estimación visual de pose de 6 grados de libertad (6-DoF). La primera etapa está orientada a realizar pruebas experimentales en tierra y en vuelo, manteniendo la estimación visual independiente del control manual.

## 1. Objetivo del proyecto

Desarrollar un sistema que permita:

- Teleoperar manualmente el Parrot Bebop 2 mediante teclado.
- Visualizar en tiempo real el video de la cámara frontal.
- Consultar la telemetría nativa del dron.
- Activar y desactivar la estimación visual mediante MapNet.
- Visualizar simultáneamente la odometría del dron y la pose estimada por visión.
- Supervisar el tiempo de inferencia y el rendimiento del sistema.

La predicción visual es independiente del control del dron. MapNet no genera comandos de movimiento ni interviene en la teleoperación.

### Alcance de la primera etapa

La primera etapa se concentra en la teleoperación manual y en evaluar el comportamiento de MapNet utilizando el dron real.

La navegación autónoma entre puntos A y B queda fuera del alcance inicial. Se considerará posteriormente, una vez evaluadas la precisión, estabilidad y velocidad de las estimaciones durante el vuelo.

## 2. Arquitectura general

El sistema se organiza en un nodo principal y tres módulos auxiliares. Todos forman parte del paquete ROS `bebop_visual_localization`.

```mermaid
flowchart LR
    subgraph DRON["Parrot Bebop 2"]
        CAM["Cámara frontal"]
        SENS["Sensores y telemetría"]
        MOT["Motores"]
    end

    subgraph ROS["bebop_driver"]
        IN["Topics de entrada"]
        OUT["Topics de salida"]
    end

    subgraph NODE["bebop_visual_localization"]
        BR["bebop_ros.py"]
        MN["mapnet.py"]
        UI["interface.py"]
        LOOP["localization_node.py"]
    end

    OP(["Operador"])

    CAM --> IN
    SENS --> IN
    IN --> BR

    BR -->|"Video y telemetría"| LOOP
    LOOP -->|"Clip de imágenes"| MN
    MN -->|"Pose estimada"| LOOP

    LOOP --> UI
    OP -->|"Teclado"| UI
    UI -->|"Acciones"| LOOP

    LOOP -->|"Comandos manuales"| BR
    BR --> OUT
    OUT --> MOT
```

### Responsabilidades de los archivos

| Archivo | Responsabilidad |
|---|---|
| `scripts/localization_node.py` | Nodo principal. Inicializa los componentes y coordina el funcionamiento del sistema. |
| `scripts/localization/bebop_ros.py` | Comunicación ROS con el Bebop. Recibe video y telemetría, y publica comandos de movimiento. |
| `scripts/localization/mapnet.py` | Construcción del modelo, carga del checkpoint, preprocesamiento y estimación de pose. |
| `scripts/localization/interface.py` | Interfaz OpenCV, HUD, visualización de información y gestión del teclado. |
| `scripts/localization/__init__.py` | Inicialización del paquete Python `localization`. |

La separación permite modificar la comunicación con el dron sin alterar MapNet, o cambiar la interfaz sin modificar el funcionamiento interno de la estimación.

## 3. Flujo de información

El nodo principal coordina los componentes del sistema:

```mermaid
sequenceDiagram
    participant D as Bebop 2
    participant R as bebop_ros.py
    participant N as localization_node.py
    participant M as mapnet.py
    participant I as interface.py
    participant O as Operador

    D->>R: Video y telemetría
    R-->>N: Último frame y estado del dron

    N->>N: Actualizar información

    opt MapNet activado
        N->>M: Clip temporal de imágenes
        M-->>N: Pose estimada y tiempo de inferencia
    end

    N->>I: Imagen y datos disponibles
    I->>I: Dibujar HUD y mostrar ventana

    O->>I: Pulsación de tecla
    I-->>N: Acción solicitada

    N->>R: Comando de teleoperación
    R->>D: cmd_vel / takeoff / land
```

### Consideraciones de ejecución

- El video debe continuar actualizándose independientemente de la predicción.
- La inferencia de MapNet se ejecuta de forma asíncrona para evitar bloquear el bucle principal.
- Se evita acumular imágenes pendientes cuando la inferencia tarda más que la llegada de nuevos frames.
- La interfaz muestra la última predicción disponible.
- Desactivar MapNet no debe interrumpir la teleoperación ni la visualización del video.

## 4. Comunicación ROS con el Bebop

El proyecto utiliza los tópicos proporcionados por `bebop_driver` (`bebop_autonomy`).

### Tópicos de entrada

| Topic | Tipo | Información |
|---|---|---|
| `/bebop/image_raw` | `sensor_msgs/Image` | Video de la cámara frontal. |
| `/bebop/odom` | `nav_msgs/Odometry` | Posición, orientación y velocidad de odometría. |
| `/bebop/states/ardrone3/PilotingState/SpeedChanged` | `bebop_msgs` | Velocidad del dron. |
| `/bebop/states/ardrone3/PilotingState/AltitudeChanged` | `bebop_msgs` | Altura estimada por el dron. |
| `/bebop/states/ardrone3/PilotingState/AttitudeChanged` | `bebop_msgs` | Orientación del dron. |
| `/bebop/states/ardrone3/PilotingState/FlyingStateChanged` | `bebop_msgs` | Estado de vuelo. |
| `/bebop/states/common/CommonState/BatteryStateChanged` | `bebop_msgs` | Nivel de batería. |

### Tópicos de salida

| Topic | Tipo | Uso |
|---|---|---|
| `/bebop/cmd_vel` | `geometry_msgs/Twist` | Comandos de movimiento manual. |
| `/bebop/takeoff` | `std_msgs/Empty` | Solicitud de despegue. |
| `/bebop/land` | `std_msgs/Empty` | Solicitud de aterrizaje. |

La comunicación se concentra en `bebop_ros.py`, que recibe y almacena la información del dron y publica los comandos de teleoperación.

## 5. Teleoperación manual

El operador controla el Bebop mediante el teclado desde la ventana principal.

### Distribución de teclas

| Tecla | Acción |
|---|---|
| `W` / `S` | Avanzar / retroceder |
| `A` / `D` | Desplazamiento lateral |
| `R` / `F` | Subir / bajar |
| `Z` / `C` | Girar |
| `ESPACIO` | Detener el movimiento |
| `T` | Despegar |
| `G` | Aterrizar |
| `M` | Activar / desactivar teleoperación |
| `P` | Activar / desactivar MapNet |
| `H` | Mostrar / ocultar HUD |
| `X` | Activar el bloqueo de comandos desde la interfaz |
| `Q` | Solicitar cierre del programa, únicamente en tierra |

Los comandos manuales se publican mediante `/bebop/cmd_vel`.

El módulo de comunicación implementa un mecanismo de vigilancia (*watchdog*) para evitar que un comando antiguo permanezca activo indefinidamente.

La tecla `X` bloquea las acciones de control desde la interfaz y detiene los comandos correspondientes. No sustituye un sistema de emergencia nativo del dron.

La pérdida de video o de comunicación debe tratarse como una condición de seguridad. Las medidas de protección deben validarse mediante pruebas controladas antes de realizar vuelos.

## 6. Estimación visual de pose: MapNet

MapNet es el modelo de aprendizaje profundo utilizado para estimar la pose de la cámara frontal del Bebop a partir de imágenes monoculares.

El modelo fue entrenado y evaluado previamente. Este repositorio integra el modelo para realizar inferencia; no incluye el proceso de entrenamiento.

### Arquitectura

La arquitectura implementada es:

```text
Entrada de imágenes
       |
       v
   ResNet-34
       |
       v
    PoseNet
       |
       v
    MapNet
       |
       v
Predicción de posición
y orientación
```

La red recibe un conjunto temporal de imágenes y produce una predicción de pose para cada una. El módulo selecciona la predicción correspondiente a la imagen central del clip.

### Modelo principal

El experimento seleccionado para la integración es:

| Parámetro | Configuración |
|---|---|
| Versión del dataset | `v3_1` |
| Experimento | `bebop_mapnet_baseline` |
| Arquitectura | ResNet-34 + PoseNet + MapNet |
| Checkpoint | `best_model.pth.tar` |
| Dropout | 0.5 |
| Steps | 3 |
| Skip | 10 |
| Seed | 7 |

El checkpoint se encuentra en:

```text
models/v3_1/bebop_mapnet_baseline/best_model.pth.tar
```

Los parámetros de inferencia se leen desde el archivo INI correspondiente, evitando duplicar manualmente la configuración del experimento en el código.

### Experimentos disponibles

El repositorio conserva cuatro experimentos:

```text
models/
├── v2_3/
│   ├── bebop_mapnet_500/
│   │   ├── bebop_mapnet_500.ini
│   │   └── best_model.pth.tar
│   ├── bebop_mapnet_baseline/
│   │   ├── bebop_mapnet_baseline.ini
│   │   └── best_model.pth.tar
│   ├── stats.txt
│   └── pose_stats.txt
│
└── v3_1/
    ├── bebop_mapnet_baseline/
    │   ├── bebop_mapnet_baseline.ini
    │   └── best_model.pth.tar
    ├── bebop_mapnet_wd1e-4/
    │   ├── bebop_mapnet_wd1e-4.ini
    │   └── best_model.pth.tar
    ├── stats.txt
    └── pose_stats.txt
```

Cada versión utiliza sus propias estadísticas de normalización. No deben intercambiarse los archivos de estadísticas entre `v2_3` y `v3_1`.

### Preprocesamiento

El módulo `mapnet.py` implementa el preprocesamiento utilizado durante la evaluación del modelo:

1. Recibir una imagen BGR.
2. Convertirla a RGB.
3. Redimensionarla mediante `Resize(256)`.
4. Convertirla a tensor.
5. Normalizar los canales RGB con las estadísticas de la versión correspondiente.

La posición predicha se desnormaliza utilizando `pose_stats.txt`.

### Entrada temporal

El experimento principal utiliza:

- `steps = 3`: tres imágenes por predicción.
- `skip = 10`: separación temporal entre las imágenes del clip.

El módulo `mapnet.py` recibe las imágenes en orden temporal. La selección de imágenes y el mantenimiento del búfer temporal corresponden al nodo principal.

El parámetro `skip` representa la separación entre imágenes del clip; no implica necesariamente que se deba ejecutar una predicción cada diez frames.

### Salida de MapNet

La predicción se representa como:

```text
[x, y, z, qx, qy, qz, qw]
```

Donde:

- `x, y, z`: posición estimada.
- `qx, qy, qz, qw`: orientación representada mediante un cuaternión.

El método `predecir()` devuelve:

```python
{
    "posicion": (x, y, z),
    "orientacion": (qx, qy, qz, qw),
    "inferencia_ms": tiempo
}
```

### Sistema de coordenadas

La representación FLU utilizada en el proyecto es:

- X: adelante.
- Y: izquierda.
- Z: arriba.

La estimación corresponde a la **pose de la cámara**, no directamente a la pose del cuerpo del dron.

Todavía no se dispone de una calibración extrínseca cámara-cuerpo que permita transformar ambas poses de manera validada.

### Rendimiento de inferencia

El tiempo de inferencia depende del procesador, la tarjeta gráfica, la versión de PyTorch y la configuración del entorno.

En las primeras pruebas de integración, realizadas en una computadora de escritorio sin aceleración CUDA disponible, se ha observado un tiempo aproximado de **3600 ms por predicción utilizando CPU**.

Este resultado es preliminar y corresponde únicamente al equipo utilizado durante esas pruebas. No representa el rendimiento definitivo del sistema.

Se contempla realizar nuevas mediciones en una computadora Dell Precision con GPU NVIDIA, utilizando aceleración CUDA, para evaluar la reducción del tiempo de inferencia.

Los resultados deberán compararse bajo condiciones equivalentes y considerando:

- Tiempo de inferencia del modelo.
- Tiempo total desde la preparación de imágenes hasta la predicción.
- FPS efectivos de inferencia.
- Uso de CPU y GPU.
- Estabilidad durante la ejecución continua.

La velocidad de inferencia es un aspecto importante para determinar la viabilidad de utilizar MapNet durante el funcionamiento del dron.

### Ejecución asíncrona

La inferencia se mantiene independiente del control manual.

La interfaz contempla mostrar:

- Estado de MapNet: activado o desactivado.
- Posición estimada.
- Orientación estimada.
- Tiempo de inferencia.
- FPS de inferencia, cuando corresponda.
- Antigüedad de la última predicción.

## 7. Visualización e interfaz

La interfaz se implementa mediante OpenCV en `interface.py`.

La ventana principal combina el video del Bebop con un HUD (*Head-Up Display*) que presenta la información relevante durante las pruebas.

### Capturas de la interfaz

#### Vista general del sistema

![Vista general de la interfaz](docs/images/img_1.png)

#### Visualización del sistema

![Visualización del sistema](docs/images/img_2.png)

#### Información de telemetría

![Información de telemetría](docs/images/img_3.png)

#### Estimación visual mediante MapNet

![Estimación visual mediante MapNet](docs/images/img_4.png)

### Información del HUD

| Información | Fuente |
|---|---|
| Video | `/bebop/image_raw` |
| Batería | Telemetría del Bebop |
| Estado de vuelo | Telemetría del Bebop |
| Altura | `AltitudeChanged` |
| Velocidad | `SpeedChanged` |
| Rumbo | `AttitudeChanged` |
| Posición y orientación odométrica | `/bebop/odom` |
| Posición y orientación estimadas | MapNet |
| Tiempo de inferencia | MapNet |
| FPS de video | Cámara |
| Estado de predicción | Nodo principal |

### Odometría y estimación visual

Se muestran dos fuentes de información:

- **Odometría:** posición y orientación reportadas por `/bebop/odom`.
- **MapNet:** posición y orientación estimadas a partir de la cámara.

Ambas fuentes se identifican por separado.

No se calcula directamente el error entre ellas hasta establecer una transformación válida entre sus sistemas de coordenadas y referencias de origen.

## 8. Seguridad y limitaciones

El proyecto está destinado inicialmente a pruebas experimentales con teleoperación manual.

Se contemplan las siguientes medidas:

| Condición | Comportamiento esperado |
|---|---|
| Comando manual vencido | Publicar velocidad cero. |
| Pérdida de video | Advertir al operador y aplicar el procedimiento de seguridad definido. |
| Telemetría desactualizada | Advertir y evitar operaciones de vuelo inseguras. |
| Batería crítica | Advertir y aplicar el procedimiento de seguridad definido. |
| Solicitud de aterrizaje | Publicar el comando de aterrizaje. |
| Cierre del programa en vuelo | No cerrar sin gestionar previamente el estado del dron. |

La predicción de MapNet no debe utilizarse como única fuente de información para controlar el vuelo.

### Limitaciones actuales

- Las etiquetas de pose utilizadas durante el entrenamiento provienen de reconstrucciones COLMAP y no constituyen una referencia independiente de verdad terreno.
- El rendimiento del modelo en los datos de evaluación no garantiza la misma precisión durante un vuelo real.
- La comunicación con la cámara y la recepción de video se han comprobado con el Bebop real.
- La carga del checkpoint y la ejecución inicial de inferencias se han comprobado en la computadora de escritorio; el rendimiento todavía debe optimizarse y medirse en la computadora con GPU NVIDIA.
- La integración de teleoperación y estimación visual requiere pruebas adicionales en condiciones controladas.
- No se ha realizado la calibración extrínseca entre la cámara y el cuerpo del dron.
- La odometría y MapNet pueden utilizar referencias y sistemas de coordenadas diferentes.
- El sistema no se considera apto para navegación autónoma hasta completar pruebas y validaciones adicionales.

## 9. Instalación y ejecución

### Requisitos

- Ubuntu compatible con ROS Noetic.
- ROS Noetic.
- Workspace Catkin.
- `bebop_driver` instalado y configurado.
- Python y dependencias compatibles con ROS Noetic.
- OpenCV.
- PyTorch.
- NumPy.
- Pillow.
- torchvision.

La versión de PyTorch y sus dependencias deben ser compatibles con el entorno Python y los controladores disponibles en la computadora.

### Compilación

Desde el workspace:

```bash
cd ~/bebop_ws
catkin_make
source devel/setup.bash
```

### Iniciar el driver

Conectar el Bebop y ejecutar el procedimiento de inicialización del `bebop_driver` correspondiente a la instalación.

Antes de iniciar el nodo, comprobar que los tópicos del dron estén disponibles:

```bash
rostopic list
```

En particular:

```bash
rostopic list | grep bebop
```

### Ejecutar el sistema

Con el driver iniciado y la conexión establecida:

```bash
rosrun bebop_visual_localization localization_node.py
```

Se recomienda realizar las primeras pruebas con el dron en tierra, sin despegarlo.

### Comprobar la sintaxis de los módulos

Desde la raíz del repositorio:

```bash
python3 -m py_compile \
    scripts/localization_node.py \
    scripts/localization/bebop_ros.py \
    scripts/localization/interface.py \
    scripts/localization/mapnet.py
```

### Verificar la carga independiente de MapNet

Para comprobar la carga del modelo principal sin iniciar ROS:

```bash
python3 -c '
import sys
sys.path.insert(0, "scripts")

from localization.mapnet import MapNetPredictor

predictor = MapNetPredictor(
    version="v3_1",
    experiment="bebop_mapnet_baseline",
    device="auto"
)

print(predictor.informacion())
'
```

Esta prueba verifica la carga de la configuración, estadísticas, arquitectura y checkpoint. No sustituye la prueba de inferencia con imágenes reales.

## 10. Estructura del repositorio

```text
bebop_visual_localization/
├── config/
├── docs/
│   └── images/
│       ├── img_1.png
│       ├── img_2.png
│       ├── img_3.png
│       └── img_4.png
├── launch/
├── models/
│   ├── v2_3/
│   │   ├── bebop_mapnet_500/
│   │   ├── bebop_mapnet_baseline/
│   │   ├── stats.txt
│   │   └── pose_stats.txt
│   └── v3_1/
│       ├── bebop_mapnet_baseline/
│       ├── bebop_mapnet_wd1e-4/
│       ├── stats.txt
│       └── pose_stats.txt
├── scripts/
│   ├── localization_node.py
│   └── localization/
│       ├── __init__.py
│       ├── bebop_ros.py
│       ├── interface.py
│       └── mapnet.py
├── CMakeLists.txt
├── package.xml
├── README.md
└── .gitignore
```

## 11. Desarrollo por etapas

| Etapa | Objetivo | Estado |
|---|---|---|
| 1 | Crear el paquete ROS y definir su arquitectura. | Implementado |
| 2 | Implementar los módulos de comunicación ROS, video y telemetría. | Implementado; recepción de video comprobada con el dron |
| 3 | Implementar la teleoperación manual mediante teclado. | Implementado; pendiente de validación en vuelo |
| 4 | Implementar la interfaz y el HUD. | Implementado y visualizado |
| 5 | Integrar MapNet, sus estadísticas y checkpoints. | Implementado |
| 6 | Verificar la carga del modelo principal. | Comprobado |
| 7 | Ejecutar inferencia durante la integración con el sistema. | Comprobado inicialmente; optimización pendiente |
| 8 | Evaluar el rendimiento con aceleración GPU. | Pendiente |
| 9 | Validar el funcionamiento integrado en tierra y en vuelo. | Pendiente |
| 10 | Evaluar el comportamiento de MapNet durante el vuelo. | Pendiente |
| 11 | Investigar una posible navegación autónoma entre puntos A y B. | Etapa futura |

---

**Proyecto:** `bebop_visual_localization`  
**Plataforma:** Parrot Bebop 2  
**Middleware:** ROS Noetic  
**Estimación visual:** MapNet (6-DoF)  
**Modelo principal:** `v3_1/bebop_mapnet_baseline`  
**Interfaz:** OpenCV