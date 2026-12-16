# Bebop Visual Localization

Sistema de localización visual y navegación experimental para el **Parrot Bebop 2**, desarrollado con **ROS Noetic** y Deep Learning.

El proyecto integra una red neuronal previamente entrenada para estimar la pose 6-DoF del dron a partir de imágenes de su cámara frontal monocular.

Su objetivo es evaluar el comportamiento del modelo en el dron real, visualizar sus predicciones en tiempo real y utilizarlas como referencia para implementar navegación autónoma entre posiciones.

**Autor:** Ricardo Ramos Morales  
**Plataforma:** Parrot Bebop 2  
**Middleware:** ROS Noetic  
**Modelo:** MapNet (previamente entrenado)

---

## 1. Funcionalidades

El sistema contempla tres modos principales de operación.

### Localización visual

- Recibe imágenes de la cámara frontal del Bebop.
- Ejecuta inferencia con el modelo MapNet previamente entrenado.
- Estima posición y orientación (6-DoF).
- Convierte las predicciones al sistema de coordenadas utilizado por el proyecto.
- Visualiza los resultados en tiempo real.
- Muestra FPS y tiempo de inferencia.

### Teleoperación

- Control manual del Bebop mediante teclado.
- Visualización simultánea del video y la pose estimada.
- Supervisión del estado del dron durante el movimiento.

### Navegación autónoma A → B

- Define una posición objetivo dentro del sistema de coordenadas del modelo.
- Utiliza la pose estimada para calcular el error respecto al objetivo.
- Ejecuta movimientos correctivos mediante un controlador de posición.
- Comprueba la llegada dentro de una tolerancia configurable.
- Permite iniciar la misión desde la interfaz mediante una tecla.

La misión utiliza la estimación visual como referencia de navegación, sin depender de GPS ni de la odometría del Bebop como fuente de posición para el controlador.

---

## 2. Interfaz

La interfaz muestra el video de la cámara frontal del Bebop con un HUD que contiene información de localización y estado del sistema.

Elementos previstos:

| Elemento | Información |
|---|---|
| CAMERA | Estado de recepción de imágenes |
| LOCALIZATION | Estado de la inferencia |
| POSITION | X, Y, Z estimados (m) |
| ORIENTATION | Roll, Pitch, Yaw |
| INFERENCE | Tiempo de inferencia (ms) |
| FPS | Frecuencia de procesamiento |
| BATTERY | Nivel de batería |
| FLIGHT STATE | Estado de vuelo |
| MODE | Localización, teleoperación o misión |
| TARGET | Posición objetivo |

También se contempla una visualización 3D de la posición y trayectoria estimadas.

---

## 3. Modos de operación y teclado

La interfaz contará con los siguientes modos:

| Tecla | Acción |
|---|---|
| `m` | Iniciar misión de navegación A → B |
| `esc` | Cancelar misión y pasar a teleoperación |
| `wasd` | Control horizontal |
| `r` / `f` | Subir / bajar |
| `z` / `c` | Girar |
| `espacio` | Aterrizaje de emergencia |
| `h` | Mostrar / ocultar HUD |
| `q` | Salir (solamente en tierra) |

Las teclas de teleoperación estarán sujetas a límites de velocidad y supervisión de seguridad.

La asignación definitiva de las teclas podrá modificarse durante el desarrollo.

---

## 4. Navegación A → B

La navegación utiliza la posición estimada por la red neuronal para calcular el desplazamiento hacia un objetivo.

El error de posición se calcula como:

\[
\mathbf{e}_p =
\mathbf{p}_{objetivo} -
\mathbf{p}_{estimada}
\]

El controlador utiliza este error para generar comandos de movimiento.

Debido al error de localización observado durante la evaluación del modelo (aproximadamente 0.30 m), la navegación utilizará una tolerancia de llegada configurable.

Parámetros previstos:

- Posición inicial: posición estimada al comenzar la misión.
- Posición objetivo: coordenadas definidas por el operador.
- Tolerancia de llegada: configurable.
- Velocidad máxima: limitada.
- Altura de vuelo: limitada y configurable.
- Tiempo máximo de misión: configurable.

La misión se ejecutará mediante una máquina de estados que supervisará el despegue, navegación, llegada y aterrizaje.

La navegación es experimental y deberá validarse progresivamente en condiciones controladas.

---

## 5. Comunicación ROS

El sistema utiliza `bebop_autonomy` para comunicarse con el Parrot Bebop 2.

### Topics de entrada

| Topic | Información |
|---|---|
| `/bebop/image_raw` | Imagen de la cámara |
| `/bebop/odom` | Odometría del driver |
| `/bebop/states/...` | Telemetría y estado del dron |

### Topics de salida

| Topic | Información |
|---|---|
| `/bebop/cmd_vel` | Comandos de movimiento |
| `/bebop/takeoff` | Despegue |
| `/bebop/land` | Aterrizaje |
| `/bebop/reset` | Reset del dron |

### Topics propios del sistema

Se contempla publicar:

| Topic | Tipo | Información |
|---|---|---|
| `/bebop/localization/pose` | `geometry_msgs/PoseStamped` | Pose estimada |
| `/bebop/localization/status` | Estado del sistema | Estado de localización |
| `/bebop/localization/inference_time` | `std_msgs/Float32` | Tiempo de inferencia |

La odometría del driver se utilizará para telemetría y supervisión, pero no como referencia de posición del controlador visual.

---

## 6. Seguridad

El sistema conservará mecanismos de seguridad para evitar movimientos no controlados.

| Evento | Respuesta |
|---|---|
| `espacio` | Solicitar aterrizaje de emergencia |
| `esc` | Cancelar misión y pasar a control manual |
| Batería crítica | Abortar misión y aterrizar |
| Pérdida de imágenes | Detener movimiento |
| Pérdida prolongada de video | Abortar misión y aterrizar |
| Pérdida de telemetría | Detener movimiento y gestionar aterrizaje seguro |
| Comandos de movimiento antiguos | Watchdog para publicar velocidad cero |
| Tiempo máximo de misión | Abortar y aterrizar |
| `Ctrl+C` | Ejecutar procedimiento de aterrizaje antes de cerrar |

La misión requerirá una comprobación previa de conexión, batería, telemetría y disponibilidad de la estimación visual.

Los límites de velocidad y altura deberán mantenerse activos tanto en teleoperación como en navegación autónoma.

**Importante:** el sistema está destinado inicialmente a pruebas experimentales. La estimación de pose no constituye por sí sola una garantía de seguridad ni de navegación autónoma confiable.

---

## 7. Requisitos

- Ubuntu 20.04.
- ROS Noetic.
- Parrot Bebop 2.
- `bebop_autonomy`.
- Python 3.
- PyTorch compatible con el entorno de ejecución.
- OpenCV.
- `cv_bridge`.
- NumPy.
- Pesos del modelo MapNet previamente entrenado.

El paquete no incluye entrenamiento de redes neuronales ni generación de datasets.

Los pesos del modelo se proporcionan externamente y deben corresponder a la arquitectura y configuración utilizadas durante su entrenamiento.

---

## 8. Instalación

El paquete forma parte del workspace `bebop_ws`.

```bash
cd ~/bebop_ws/src
```

Clonar el repositorio:

```bash
git clone https://github.com/ricardoRamoM/bebop_visual_localization.git
```

Instalar dependencias ROS:

```bash
cd ~/bebop_ws
rosdep install --from-paths src --ignore-src -r -y
```

Compilar:

```bash
catkin_make
source devel/setup.bash
```

---

## 9. Uso

Encender el Bebop 2 y conectar la computadora a su red WiFi.

Iniciar ROS:

```bash
roscore
```

Iniciar el driver:

```bash
roslaunch bebop_driver bebop_node.launch
```

Ejecutar el sistema de localización:

```bash
rosrun bebop_visual_localization localization_node.py
```

Los comandos y archivos de lanzamiento definitivos se actualizarán conforme avance la implementación.

---

## 10. Estructura del proyecto

```text
bebop_visual_localization/
│
├── config/
│   ├── camera.yaml
│   └── localization.yaml
│
├── launch/
│   └── localization.launch
│
├── models/
│   └── README.md
│
├── scripts/
│   ├── localization_node.py
│   │
│   └── localization/
│       ├── bebop_ros.py
│       ├── mapnet.py
│       ├── preprocessing.py
│       ├── pose_estimator.py
│       ├── coordinate_frames.py
│       ├── controller.py
│       ├── mission.py
│       ├── safety.py
│       ├── interface.py
│       └── visualization.py
│
├── docs/
│
├── CMakeLists.txt
├── package.xml
├── README.md
└── .gitignore
```

---

## 11. Estado del desarrollo

Proyecto en desarrollo.

Las etapas contempladas son:

1. Configuración del paquete ROS e integración con el Bebop.
2. Integración del modelo MapNet previamente entrenado.
3. Visualización de la pose estimada en tiempo real.
4. Implementación de teleoperación.
5. Desarrollo del controlador de navegación A → B.
6. Integración de la máquina de estados y mecanismos de seguridad.
7. Pruebas experimentales con el Parrot Bebop 2.

---

## 12. Origen y créditos

El proyecto retoma la experiencia de desarrollo del sistema de control y visualización presentado en Expo UDLAP 2026 [(`bebop_expo26`)](https://github.com/ricardoRamoM/bebop_expo26).

La red neuronal y los procedimientos de estimación de pose se desarrollaron durante las prácticas profesionales realizadas en INAOE.

Utiliza `bebop_autonomy` de AutonomyLab como driver para el Parrot Bebop 2.

Autor: Ricardo Ramos Morales  
GitHub: [@ricardoRamoM](https://github.com/ricardoRamoM)