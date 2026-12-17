#!/usr/bin/env python3
"""
bebop_ros.py

Comunicacion ROS con Parrot Bebop 2 para el proyecto
bebop_visual_localization.

Responsabilidades:
    - Inicializacion del nodo ROS.
    - Recepcion de video.
    - Recepcion de telemetria.
    - Recepcion de odometria.
    - Publicacion de comandos de movimiento.
    - Despegue y aterrizaje.

No incluye:
    - Navegacion autonoma.
    - Misiones.
    - Inferencia MapNet.
    - Control de posicion.

Requiere:
    - ROS Noetic
    - bebop_driver
    - bebop_msgs
    - nav_msgs
    - geometry_msgs
    - sensor_msgs
    - std_msgs
"""

import math
import threading
import time

import numpy as np
import rospy

from std_msgs.msg import Empty
from geometry_msgs.msg import Twist
from sensor_msgs.msg import Image

from nav_msgs.msg import Odometry

from bebop_msgs.msg import (
    Ardrone3PilotingStateSpeedChanged,
    Ardrone3PilotingStateAltitudeChanged,
    Ardrone3PilotingStateAttitudeChanged,
    Ardrone3PilotingStateFlyingStateChanged,
    CommonCommonStateBatteryStateChanged,
)


# ============================================================
# CONFIGURACION
# ============================================================

TOPIC_VIDEO = "/bebop/image_raw"
TOPIC_ODOM = "/bebop/odom"

TOPIC_TAKEOFF = "/bebop/takeoff"
TOPIC_LAND = "/bebop/land"
TOPIC_CMD = "/bebop/cmd_vel"

TOPIC_SPEED = (
    "/bebop/states/ardrone3/PilotingState/SpeedChanged"
)

TOPIC_ALTITUDE = (
    "/bebop/states/ardrone3/PilotingState/AltitudeChanged"
)

TOPIC_ATTITUDE = (
    "/bebop/states/ardrone3/PilotingState/AttitudeChanged"
)

TOPIC_FLYING_STATE = (
    "/bebop/states/ardrone3/PilotingState/FlyingStateChanged"
)

TOPIC_BATTERY = (
    "/bebop/states/common/CommonState/BatteryStateChanged"
)


# Frecuencia de publicacion de comandos
STICK_HZ = 20

# Limite de los comandos publicados
STICK_MAX = 0.20

# Tiempo maximo sin recibir un nuevo comando
TIMEOUT_SETPOINT = 1.0

# Escalas de movimiento
ESCALA_VELOCIDAD = 0.6
ESCALA_LATERAL = 0.6

# Convenios de movimiento
INVERTIR_ADELANTE = False
INVERTIR_DERECHA = False
INVERTIR_ARRIBA = False
INVERTIR_GIRO = False


# ============================================================
# FUNCIONES AUXILIARES
# ============================================================

def limitar(valor, minimo, maximo):
    """Limita un valor a un intervalo."""
    return max(minimo, min(maximo, float(valor)))


def normaliza_angulo(angulo):
    """Normaliza un angulo al intervalo [-180, 180)."""
    return (angulo + 180.0) % 360.0 - 180.0


def quaternion_a_euler(q):
    """
    Convierte un quaternion ROS a angulos de Euler.

    Devuelve:
        roll, pitch, yaw en grados.
    """

    sinr = 2.0 * (q.w * q.x + q.y * q.z)
    cosr = 1.0 - 2.0 * (q.x * q.x + q.y * q.y)
    roll = math.atan2(sinr, cosr)

    sinp = 2.0 * (q.w * q.y - q.z * q.x)

    if abs(sinp) >= 1:
        pitch = math.copysign(math.pi / 2.0, sinp)
    else:
        pitch = math.asin(sinp)

    siny = 2.0 * (q.w * q.z + q.x * q.y)
    cosy = 1.0 - 2.0 * (q.y * q.y + q.z * q.z)
    yaw = math.atan2(siny, cosy)

    return (
        math.degrees(roll),
        math.degrees(pitch),
        math.degrees(yaw),
    )


# ============================================================
# CONEXION ROS
# ============================================================

def conectar():
    """
    Inicializa el nodo ROS.

    Debe llamarse antes de crear LectorVideo o Dron.
    """

    if not rospy.core.is_initialized():
        rospy.init_node(
            "bebop_visual_localization",
            anonymous=False,
            disable_signals=True,
        )

    rospy.loginfo(
        "[BEBOP] Nodo bebop_visual_localization iniciado"
    )


# ============================================================
# LECTOR DE VIDEO
# ============================================================

class LectorVideo:
    """
    Recibe imagenes de la camara frontal del Bebop.

    Se suscribe a:
        /bebop/image_raw

    Convierte:
        bgr8 -> BGR
        rgb8 -> BGR
        mono8 -> BGR

    leer() devuelve:
        frame, secuencia

    frame:
        Ultimo frame recibido.

    secuencia:
        Numero de frames recibidos.
    """

    def __init__(self, topic=TOPIC_VIDEO):

        self._lock = threading.Lock()

        self._frame = None
        self._seq = 0

        self.frames_perdidos = 0
        self.reconexiones = 0

        self._activo = True

        self._sub = rospy.Subscriber(
            topic,
            Image,
            self._callback,
            queue_size=1,
            buff_size=2 ** 24,
        )

        rospy.loginfo(
            f"[VIDEO] Suscrito a {topic}"
        )

    def _callback(self, msg):

        try:

            if msg.encoding in ("bgr8", "rgb8"):

                canales = 3

                datos = np.frombuffer(
                    msg.data,
                    dtype=np.uint8,
                )

                # Considerar posible padding por fila.
                imagen = datos.reshape(
                    msg.height,
                    msg.step,
                )

                imagen = imagen[:, :msg.width * canales]

                imagen = imagen.reshape(
                    msg.height,
                    msg.width,
                    canales,
                )

                if msg.encoding == "rgb8":
                    imagen = imagen[:, :, ::-1]

                imagen = np.ascontiguousarray(imagen)

            elif msg.encoding == "mono8":

                datos = np.frombuffer(
                    msg.data,
                    dtype=np.uint8,
                )

                imagen = datos.reshape(
                    msg.height,
                    msg.step,
                )

                imagen = imagen[:, :msg.width]

                imagen = np.repeat(
                    imagen[:, :, np.newaxis],
                    3,
                    axis=2,
                )

                imagen = np.ascontiguousarray(imagen)

            else:

                self.frames_perdidos += 1

                rospy.logwarn_throttle(
                    5.0,
                    f"[VIDEO] Encoding no soportado: {msg.encoding}",
                )

                return

        except Exception as error:

            self.frames_perdidos += 1

            rospy.logwarn_throttle(
                5.0,
                f"[VIDEO] Error convirtiendo imagen: {error}",
            )

            return

        with self._lock:

            if not self._activo:
                return

            self._frame = imagen
            self._seq += 1

    def abierto(self):
        """Indica si ROS y el lector siguen activos."""

        return (
            self._activo
            and not rospy.is_shutdown()
        )

    def leer(self):
        """
        Devuelve el ultimo frame y su numero de secuencia.

        No espera a que llegue un frame nuevo.
        """

        with self._lock:

            return self._frame, self._seq

    def detener(self):
        """Cancela la suscripcion de video."""

        with self._lock:

            if not self._activo:
                return

            self._activo = False

        self._sub.unregister()

        rospy.loginfo("[VIDEO] Suscripcion detenida")


# ============================================================
# COMUNICACION CON EL DRON
# ============================================================

class Dron:

    def __init__(self):

        self._lock = threading.Lock()

        # ----------------------------------------------------
        # TELEMETRIA
        # ----------------------------------------------------

        self._bateria = None

        self._vel = (0.0, 0.0, 0.0)

        self._alt = 0.0

        self._roll = 0.0
        self._pitch = 0.0
        self._yaw_deg = 0.0

        self._flying_state = "unknown"

        self._pos_odom = (0.0, 0.0, 0.0)
        self._orientacion_odom = (0.0, 0.0, 0.0)

        self._odom_frame = ""
        self._odom_child_frame = ""

        self._t_bateria = 0.0
        self._t_velocidad = 0.0
        self._t_altitud = 0.0
        self._t_actitud = 0.0
        self._t_estado = 0.0
        self._t_odom = 0.0

        # ----------------------------------------------------
        # ESTADO DEL CONTROL
        # ----------------------------------------------------

        self._setpoint = Twist()

        self._t_set = time.monotonic()

        self._activo = False

        self._cerrado = False

        self.en_vuelo = False
        self.despegue_comandado = False

        # ----------------------------------------------------
        # PUBLICADORES
        # ----------------------------------------------------

        self.pub_takeoff = rospy.Publisher(
            TOPIC_TAKEOFF,
            Empty,
            queue_size=1,
        )

        self.pub_land = rospy.Publisher(
            TOPIC_LAND,
            Empty,
            queue_size=1,
        )

        self.pub_cmd = rospy.Publisher(
            TOPIC_CMD,
            Twist,
            queue_size=1,
        )

        # ----------------------------------------------------
        # SUSCRIPTORES
        # ----------------------------------------------------

        self._subs = [

            rospy.Subscriber(
                TOPIC_SPEED,
                Ardrone3PilotingStateSpeedChanged,
                self._cb_speed,
                queue_size=1,
            ),

            rospy.Subscriber(
                TOPIC_ALTITUDE,
                Ardrone3PilotingStateAltitudeChanged,
                self._cb_altitude,
                queue_size=1,
            ),

            rospy.Subscriber(
                TOPIC_ATTITUDE,
                Ardrone3PilotingStateAttitudeChanged,
                self._cb_attitude,
                queue_size=1,
            ),

            rospy.Subscriber(
                TOPIC_FLYING_STATE,
                Ardrone3PilotingStateFlyingStateChanged,
                self._cb_flying_state,
                queue_size=1,
            ),

            rospy.Subscriber(
                TOPIC_BATTERY,
                CommonCommonStateBatteryStateChanged,
                self._cb_battery,
                queue_size=1,
            ),

            rospy.Subscriber(
                TOPIC_ODOM,
                Odometry,
                self._cb_odom,
                queue_size=1,
            ),
        ]

        # ----------------------------------------------------
        # WATCHDOG
        # ----------------------------------------------------

        self._timer = rospy.Timer(
            rospy.Duration(1.0 / STICK_HZ),
            self._tick_stick,
        )

        rospy.loginfo("[DRON] Comunicacion inicializada")

    # ========================================================
    # CALLBACKS DE TELEMETRIA
    # ========================================================

    def _cb_speed(self, msg):

        with self._lock:

            self._vel = (
                msg.speedX,
                msg.speedY,
                msg.speedZ,
            )

            self._t_velocidad = time.monotonic()

    def _cb_altitude(self, msg):

        with self._lock:

            self._alt = msg.altitude
            self._t_altitud = time.monotonic()

    def _cb_attitude(self, msg):

        with self._lock:

            self._roll = math.degrees(msg.roll)
            self._pitch = math.degrees(msg.pitch)
            self._yaw_deg = math.degrees(msg.yaw)

            self._t_actitud = time.monotonic()

    def _cb_flying_state(self, msg):

        estado = str(msg.state)

        estados_activos = {
            "takingoff",
            "hovering",
            "flying",
            "landing",
            "emergency",
        }

        with self._lock:

            self._flying_state = estado

            self.en_vuelo = (
                estado.lower() in estados_activos
            )

            if estado.lower() == "landed":

                self.en_vuelo = False
                self.despegue_comandado = False

            self._t_estado = time.monotonic()

    def _cb_battery(self, msg):

        with self._lock:

            self._bateria = msg.percent
            self._t_bateria = time.monotonic()

    def _cb_odom(self, msg):

        p = msg.pose.pose.position
        q = msg.pose.pose.orientation

        orientacion = quaternion_a_euler(q)

        with self._lock:

            self._pos_odom = (
                p.x,
                p.y,
                p.z,
            )

            self._orientacion_odom = orientacion

            self._odom_frame = msg.header.frame_id
            self._odom_child_frame = msg.child_frame_id

            self._t_odom = time.monotonic()

    # ========================================================
    # CONTROL DE MOVIMIENTO
    # ========================================================

    def _tick_stick(self, _event):

        with self._lock:

            if not self._activo or self._cerrado:
                return

            tiempo_transcurrido = (
                time.monotonic() - self._t_set
            )

            if tiempo_transcurrido > TIMEOUT_SETPOINT:

                comando = Twist()

            else:

                comando = self._setpoint

        self.pub_cmd.publish(comando)

    def _set(self, x=0.0, y=0.0, z=0.0, yaw=0.0):

        comando = Twist()

        comando.linear.x = limitar(
            x, -STICK_MAX, STICK_MAX
        )

        comando.linear.y = limitar(
            y, -STICK_MAX, STICK_MAX
        )

        comando.linear.z = limitar(
            z, -STICK_MAX, STICK_MAX
        )

        comando.angular.z = limitar(
            yaw, -STICK_MAX, STICK_MAX
        )

        with self._lock:

            if self._cerrado or not self._activo:
                return False

            self._setpoint = comando
            self._t_set = time.monotonic()

        return True
    
    def habilitar_sticks(self):

        with self._lock:

            if self._cerrado:
                return False

            self._setpoint = Twist()
            self._t_set = time.monotonic()
            self._activo = True

        rospy.loginfo("[DRON] Control habilitado")

        return True

    def deshabilitar_sticks(self):
        """
        Desactiva la publicación periódica de comandos
        y envía un comando neutro al Bebop.
        """

        with self._lock:

            if self._cerrado:
                return False

            self._setpoint = Twist()
            self._t_set = time.monotonic()
            self._activo = False

        # Enviar un comando neutro inmediatamente.
        self.pub_cmd.publish(Twist())

        rospy.loginfo("[DRON] Control deshabilitado")

        return True

    def mover(
        self,
        adelante=0.0,
        derecha=0.0,
        arriba=0.0,
        giro=0.0,
    ):
        """
        Recibe comandos normalizados.

        adelante:
            Positivo = avanzar.

        derecha:
            Positivo = desplazarse a la derecha.

        arriba:
            Positivo = ascender.

        giro:
            Positivo = giro horario.

        Los valores se limitan posteriormente a STICK_MAX.
        """

        if INVERTIR_ADELANTE:
            adelante = -adelante

        if INVERTIR_DERECHA:
            derecha = -derecha

        if INVERTIR_ARRIBA:
            arriba = -arriba

        if INVERTIR_GIRO:
            giro = -giro

        k = ESCALA_VELOCIDAD

        self._set(
            x=adelante * k,
            y=-derecha * k * ESCALA_LATERAL,
            z=arriba * k,
            yaw=-giro * k,
        )

    def detener(self):
        """
        Establece un comando neutro.

        Si los sticks están desactivados, envía
        directamente un comando neutro.
        """

        with self._lock:

            if self._cerrado:
                return

            self._setpoint = Twist()
            self._t_set = time.monotonic()

            activo = self._activo

        if not activo:
            self.pub_cmd.publish(Twist())

    # ========================================================
    # DESPEGUE Y ATERRIZAJE
    # ========================================================

    @property
    def puede_estar_volando(self):

        with self._lock:

            return (
                self.en_vuelo
                or self.despegue_comandado
            )

    def despegar(self):

        with self._lock:

            if self._cerrado:
                rospy.logwarn(
                    "[DRON] No se puede despegar: conexion cerrada"
                )
                return False

            if self.en_vuelo or self.despegue_comandado:
                rospy.logwarn(
                    "[DRON] El dron ya esta volando o despegando"
                )
                return False

            self.despegue_comandado = True

        self.detener()

        self.pub_takeoff.publish(Empty())

        rospy.loginfo("[DRON] Comando de despegue enviado")

        return True

    def aterrizar(self):

        if not self.puede_estar_volando:

            rospy.logwarn(
                "[DRON] El dron no aparece en vuelo"
            )

            return False

        # Detener movimiento antes de solicitar aterrizaje.
        self.detener()

        self.pub_cmd.publish(Twist())

        self.pub_land.publish(Empty())

        rospy.loginfo("[DRON] Comando de aterrizaje enviado")

        return True

    # ========================================================
    # CONSULTA DE TELEMETRIA
    # ========================================================

    def telemetria(self):
        """
        Devuelve una copia de la telemetria mas reciente.

        Las posiciones y orientaciones de odometria pertenecen
        al sistema de referencia publicado por /bebop/odom.
        No representan la pose MapNet.
        """

        ahora = time.monotonic()

        with self._lock:

            return {

                "bateria": self._bateria,

                "velocidad": self._vel,

                "altitud": self._alt,

                "actitud": {
                    "roll": self._roll,
                    "pitch": self._pitch,
                    "yaw": self._yaw_deg,
                },

                "estado_vuelo": self._flying_state,

                "en_vuelo": self.en_vuelo,

                "odom": {
                    "posicion": self._pos_odom,
                    "orientacion": self._orientacion_odom,
                    "frame_id": self._odom_frame,
                    "child_frame_id": self._odom_child_frame,
                },

                "tiempo": {
                    "bateria": (
                        ahora - self._t_bateria
                        if self._t_bateria else None
                    ),

                    "velocidad": (
                        ahora - self._t_velocidad
                        if self._t_velocidad else None
                    ),

                    "altitud": (
                        ahora - self._t_altitud
                        if self._t_altitud else None
                    ),

                    "actitud": (
                        ahora - self._t_actitud
                        if self._t_actitud else None
                    ),

                    "estado": (
                        ahora - self._t_estado
                        if self._t_estado else None
                    ),

                    "odom": (
                        ahora - self._t_odom
                        if self._t_odom else None
                    ),
                },
            }

    def estado(self):
        """Devuelve un resumen del estado del dron."""

        with self._lock:

            return {
                "bateria": self._bateria,
                "modo": self._flying_state,
                "en_vuelo": self.en_vuelo,
                "heading": normaliza_angulo(-self._yaw_deg),
            }

    def velocidad(self):

        with self._lock:
            return self._vel

    def altura(self):

        with self._lock:
            return self._alt

    def posicion_odom(self):
        """Devuelve (x, y, z) en metros, frame odom."""

        with self._lock:
            return self._pos_odom

    def orientacion_odom(self):
        """Devuelve (roll, pitch, yaw) en grados."""

        with self._lock:
            return self._orientacion_odom

    # ========================================================
    # CIERRE
    # ========================================================

    def cerrar(self):
        """
        Cierra la comunicacion del modulo.

        Por seguridad, no permite cerrar la conexion mientras
        el dron este volando o despegando.

        El aterrizaje debe solicitarse explicitamente mediante
        aterrizar() y debe confirmarse mediante la telemetria.
        """

        with self._lock:

            if self._cerrado:
                return True

            if self.en_vuelo or self.despegue_comandado:

                rospy.logwarn(
                    "[DRON] No se puede cerrar la conexion: "
                    "el dron podria estar en vuelo."
                )

                return False

            self._activo = False
            self._setpoint = Twist()
            self._cerrado = True

        # Enviar comando neutro.
        self.pub_cmd.publish(Twist())

        self._timer.shutdown()

        for sub in self._subs:
            sub.unregister()

        rospy.loginfo("[DRON] Comunicacion cerrada")

        return True