#!/usr/bin/env python3
"""
interface.py

Interfaz visual y controles de teclado para
bebop_visual_localization.

Responsabilidades:
    - Mostrar video del Parrot Bebop 2.
    - Mostrar telemetria.
    - Mostrar informacion de MapNet.
    - Mostrar FPS y tiempo de inferencia.
    - Gestionar teleoperacion.
    - Gestionar bloqueo de emergencia.
    - Recibir comandos de teclado.

No incluye:
    - Comunicacion directa con ROS.
    - Procesamiento de imagenes para MapNet.
    - Inferencia de redes neuronales.
    - Navegacion autonoma.
"""

import time

import cv2
import numpy as np


# ============================================================
# CONFIGURACION
# ============================================================

NOMBRE_VENTANA = "Bebop Visual Localization"

ANCHO_VENTANA = 1280
ALTO_VENTANA = 720

CONTROL = 0.25

TIMEOUT_TECLA = 0.20

# ============================================================
# INTERFAZ
# ============================================================


class Interfaz:

    def __init__(self, dron):

        self.dron = dron

        # ----------------------------------------------------
        # ESTADOS
        # ----------------------------------------------------

        self.hud_visible = True

        self.mapnet_activo = False

        self.teleop_activo = False

        self.emergencia_activa = False

        self.cerrar_solicitado = False

        # ----------------------------------------------------
        # CONTROL DE TECLADO
        # ----------------------------------------------------

        self._ultima_tecla_movimiento = None

        self._t_ultima_tecla = 0.0

        self._movimiento_activo = False

        # ----------------------------------------------------
        # FPS
        # ----------------------------------------------------

        self._t_fps = time.monotonic()

        self._frames = 0

        self.fps = 0.0

        # ----------------------------------------------------
        # VENTANA
        # ----------------------------------------------------

        cv2.namedWindow(
            NOMBRE_VENTANA,
            cv2.WINDOW_NORMAL,
        )

        cv2.resizeWindow(
            NOMBRE_VENTANA,
            ANCHO_VENTANA,
            ALTO_VENTANA,
        )

        print("\n[INTERFAZ] Ventana iniciada")

        print("\nControles:")
        print("  H         Mostrar / ocultar HUD")
        print("  M         Activar / desactivar teleoperacion")
        print("  P         Activar / desactivar MapNet")
        print("  X         EMERGENCIA")
        print("  Q         Cerrar sistema")
        print("  T         Despegar")
        print("  G         Aterrizar")
        print("  ESPACIO   Detener movimiento")

        print("\nMovimiento (solo con teleoperacion activa):")
        print("  W/S       Adelante / atras")
        print("  A/D       Izquierda / derecha")
        print("  R/F       Subir / bajar")
        print("  Z/C       Girar izquierda / derecha")

    # ========================================================
    # FPS
    # ========================================================

    def _actualizar_fps(self):

        self._frames += 1

        ahora = time.monotonic()

        dt = ahora - self._t_fps

        if dt >= 1.0:

            self.fps = self._frames / dt

            self._frames = 0

            self._t_fps = ahora

        return self.fps

    # ========================================================
    # DIBUJO DE TEXTO
    # ========================================================

    @staticmethod
    def _texto(
        imagen,
        texto,
        x,
        y,
        escala=0.45,
        grosor=1,
        color=(255, 255, 255),
    ):
        """
        Dibuja texto directamente sobre el video.

        Se utiliza un contorno oscuro para mejorar
        la visibilidad sin crear paneles de fondo.
        """

        texto = str(texto)

        cv2.putText(
            imagen,
            texto,
            (int(x), int(y)),
            cv2.FONT_HERSHEY_SIMPLEX,
            escala,
            (0, 0, 0),
            grosor + 2,
            cv2.LINE_AA,
        )

        cv2.putText(
            imagen,
            texto,
            (int(x), int(y)),
            cv2.FONT_HERSHEY_SIMPLEX,
            escala,
            color,
            grosor,
            cv2.LINE_AA,
        )

    @staticmethod
    def _formatear(valor, decimales=2):

        if valor is None:
            return "N/D"

        try:
            return f"{float(valor):.{decimales}f}"

        except (TypeError, ValueError):
            return "N/D"

    # ========================================================
    # VIDEO
    # ========================================================

    def _preparar_frame(self, frame):

        if frame is None:

            imagen = np.zeros(
                (ALTO_VENTANA, ANCHO_VENTANA, 3),
                dtype=np.uint8,
            )

            self._texto(
                imagen,
                "Esperando video del Bebop...",
                30,
                60,
                escala=0.8,
            )

            return imagen

        if frame.ndim == 2:

            frame = cv2.cvtColor(
                frame,
                cv2.COLOR_GRAY2BGR,
            )

        if frame.ndim != 3 or frame.shape[2] != 3:

            imagen = np.zeros(
                (ALTO_VENTANA, ANCHO_VENTANA, 3),
                dtype=np.uint8,
            )

            self._texto(
                imagen,
                "Formato de video no valido",
                30,
                60,
            )

            return imagen

        return frame.copy()

    # ========================================================
    # HUD SUPERIOR
    # ========================================================

    def _dibujar_estado(self, imagen, telemetria):

        alto, ancho = imagen.shape[:2]

        escala = max(0.35, min(0.55, alto / 850.0))

        estado = telemetria.get(
            "estado_vuelo",
            "unknown",
        )

        bateria = telemetria.get("bateria")

        bateria_txt = (
            f"{bateria}%"
            if bateria is not None
            else "N/D"
        )

        # Estado del dron.
        self._texto(
            imagen,
            f"BEBOP 2 | {str(estado).upper()}",
            12,
            25,
            escala,
        )

        # Bateria a la derecha.
        texto_bateria = f"Bateria: {bateria_txt}"

        tam = cv2.getTextSize(
            texto_bateria,
            cv2.FONT_HERSHEY_SIMPLEX,
            escala,
            1,
        )[0][0]

        self._texto(
            imagen,
            texto_bateria,
            ancho - tam - 12,
            25,
            escala,
        )

        # Estados de los subsistemas.
        if self.emergencia_activa:

            estado_control = "EMERGENCIA"

            color = (0, 0, 255)

        elif self.teleop_activo:

            estado_control = "TELEOP ON"

            color = (0, 255, 0)

        else:

            estado_control = "TELEOP OFF"

            color = (255, 255, 255)

        self._texto(
            imagen,
            estado_control,
            12,
            50,
            escala,
            color=color,
        )

        estado_mapnet = (
            "MAPNET ON"
            if self.mapnet_activo
            else "MAPNET OFF"
        )

        self._texto(
            imagen,
            estado_mapnet,
            ancho - 145,
            50,
            escala,
        )

    # ========================================================
    # HUD INFERIOR
    # ========================================================

    def _dibujar_hud(self, imagen, telemetria):

        if not self.hud_visible:
            return

        alto, ancho = imagen.shape[:2]

        # Escala adaptada al tamaño del video.
        escala = max(0.30, min(0.43, alto / 1100.0))

        separacion = ancho / 4.0

        # ----------------------------------------------------
        # TELEMETRIA
        # ----------------------------------------------------

        velocidad = telemetria.get(
            "velocidad",
            (0.0, 0.0, 0.0),
        )

        altitud = telemetria.get(
            "altitud",
            0.0,
        )

        vx, vy, vz = velocidad

        x1 = 12

        self._texto(
            imagen,
            "TELEMETRIA",
            x1,
            alto - 115,
            escala,
            grosor=2,
        )

        self._texto(
            imagen,
            f"Alt: {self._formatear(altitud)} m",
            x1,
            alto - 88,
            escala,
        )

        self._texto(
            imagen,
            f"Vx: {self._formatear(vx)} m/s",
            x1,
            alto - 65,
            escala,
        )

        self._texto(
            imagen,
            f"Vy: {self._formatear(vy)} m/s",
            x1,
            alto - 42,
            escala,
        )

        self._texto(
            imagen,
            f"Vz: {self._formatear(vz)} m/s",
            x1,
            alto - 19,
            escala,
        )

        # ----------------------------------------------------
        # ACTITUD
        # ----------------------------------------------------

        actitud = telemetria.get(
            "actitud",
            {},
        )

        x2 = int(separacion)

        self._texto(
            imagen,
            "ACTITUD",
            x2,
            alto - 115,
            escala,
            grosor=2,
        )

        self._texto(
            imagen,
            f"Roll: {self._formatear(actitud.get('roll'))}",
            x2,
            alto - 88,
            escala,
        )

        self._texto(
            imagen,
            f"Pitch: {self._formatear(actitud.get('pitch'))}",
            x2,
            alto - 65,
            escala,
        )

        self._texto(
            imagen,
            f"Yaw: {self._formatear(actitud.get('yaw'))}",
            x2,
            alto - 42,
            escala,
        )

        # ----------------------------------------------------
        # ODOMETRIA ROS
        # ----------------------------------------------------

        odom = telemetria.get("odom", {})

        posicion = odom.get(
            "posicion",
            (0.0, 0.0, 0.0),
        )

        orientacion = odom.get(
            "orientacion",
            (0.0, 0.0, 0.0),
        )

        frame_id = odom.get(
            "frame_id",
            "N/D",
        )

        px, py, pz = posicion

        _, _, yaw_odom = orientacion

        x3 = int(2 * separacion)

        self._texto(
            imagen,
            "ODOMETRIA ROS",
            x3,
            alto - 115,
            escala,
            grosor=2,
        )

        self._texto(
            imagen,
            f"X: {self._formatear(px)} m",
            x3,
            alto - 88,
            escala,
        )

        self._texto(
            imagen,
            f"Y: {self._formatear(py)} m",
            x3,
            alto - 65,
            escala,
        )

        self._texto(
            imagen,
            f"Z: {self._formatear(pz)} m",
            x3,
            alto - 42,
            escala,
        )

        self._texto(
            imagen,
            f"Yaw: {self._formatear(yaw_odom)} deg",
            x3,
            alto - 19,
            escala,
        )

        # ----------------------------------------------------
        # RENDIMIENTO
        # ----------------------------------------------------

        x4 = int(3 * separacion)

        self._texto(
            imagen,
            "RENDIMIENTO",
            x4,
            alto - 115,
            escala,
            grosor=2,
        )

        self._texto(
            imagen,
            f"FPS: {self.fps:.1f}",
            x4,
            alto - 88,
            escala,
        )

        self._texto(
            imagen,
            f"Frame: {frame_id}",
            x4,
            alto - 65,
            escala,
        )

        if self.mapnet_activo:
            estado = "Prediccion activa"
        else:
            estado = "Prediccion inactiva"

        self._texto(
            imagen,
            estado,
            x4,
            alto - 42,
            escala,
        )

    # ========================================================
    # INFORMACION MAPNET
    # ========================================================

    def _dibujar_mapnet(self, imagen, mapnet_info):

        if not self.mapnet_activo:
            return

        alto, ancho = imagen.shape[:2]

        escala = max(0.32, min(0.48, alto / 1000.0))

        if mapnet_info is None:

            self._texto(
                imagen,
                "MAPNET: esperando prediccion...",
                12,
                85,
                escala,
            )

            return

        posicion = mapnet_info.get("posicion")

        orientacion = mapnet_info.get("orientacion")

        tiempo_ms = mapnet_info.get("inferencia_ms")

        self._texto(
            imagen,
            "PREDICCION MAPNET (POSE DE CAMARA)",
            12,
            82,
            escala,
            grosor=2,
        )

        if posicion is not None:

            x, y, z = posicion

            self._texto(
                imagen,
                f"X: {self._formatear(x)} m",
                12,
                108,
                escala,
            )

            self._texto(
                imagen,
                f"Y: {self._formatear(y)} m",
                12,
                132,
                escala,
            )

            self._texto(
                imagen,
                f"Z: {self._formatear(z)} m",
                12,
                156,
                escala,
            )

        if tiempo_ms is not None:

            self._texto(
                imagen,
                f"Inferencia: {self._formatear(tiempo_ms)} ms",
                12,
                180,
                escala,
            )

        if orientacion is not None:

            qx, qy, qz, qw = orientacion

            self._texto(
                imagen,
                f"Q: {qx:.2f}, {qy:.2f}, {qz:.2f}, {qw:.2f}",
                12,
                204,
                escala,
            )

    # ========================================================
    # CONTROL DE MOVIMIENTO
    # ========================================================

    def _detener_movimiento(self):

        self.dron.detener()

        self._ultima_tecla_movimiento = None

        self._movimiento_activo = False

    def _ejecutar_movimiento(self, tecla):

        if not self.teleop_activo:
            return False

        if self.emergencia_activa:
            return False

        movimientos = {

            ord("w"): {"adelante": CONTROL},

            ord("s"): {"adelante": -CONTROL},

            ord("a"): {"derecha": -CONTROL},

            ord("d"): {"derecha": CONTROL},

            ord("r"): {"arriba": CONTROL},

            ord("f"): {"arriba": -CONTROL},

            ord("z"): {"giro": -CONTROL},

            ord("c"): {"giro": CONTROL},
        }

        if tecla not in movimientos:
            return False

        comando = movimientos[tecla]

        self.dron.mover(**comando)

        self._ultima_tecla_movimiento = tecla

        self._t_ultima_tecla = time.monotonic()

        self._movimiento_activo = True

        return True

    def _actualizar_movimiento(self):

        if not self._movimiento_activo:
            return

        dt = time.monotonic() - self._t_ultima_tecla

        if dt > TIMEOUT_TECLA:

            self._detener_movimiento()

    # ========================================================
    # TELEOPERACION
    # ========================================================

    def _alternar_teleoperacion(self):

        if self.emergencia_activa:

            print(
                "[INTERFAZ] Teleoperacion bloqueada "
                "por emergencia."
            )

            return

        if self.teleop_activo:

            self._detener_movimiento()

            if self.dron.deshabilitar_sticks():

                self.teleop_activo = False

                print("[INTERFAZ] TELEOPERACION DESACTIVADA")

        else:

            if self.dron.habilitar_sticks():

                self.teleop_activo = True

                print("[INTERFAZ] TELEOPERACION ACTIVADA")

    # ========================================================
    # EMERGENCIA
    # ========================================================

    def _activar_emergencia(self):

        if self.emergencia_activa:
            return

        self._detener_movimiento()

        self.dron.deshabilitar_sticks()

        self.teleop_activo = False

        self.emergencia_activa = True

        print("\n================================")
        print(" EMERGENCIA ACTIVADA")
        print("================================")

        print(
            "Movimiento y despegue bloqueados."
        )

        print(
            "El aterrizaje sigue disponible mediante G."
        )

    # ========================================================
    # TECLADO
    # ========================================================

    def _procesar_tecla(self, tecla):

        if tecla == -1:
            return

        tecla = tecla & 0xFF

        # Normalizar letras a minusculas.
        if 65 <= tecla <= 90:
            tecla += 32

        # ----------------------------------------------------
        # MOVIMIENTO
        # ----------------------------------------------------

        if self._ejecutar_movimiento(tecla):
            return

        # ----------------------------------------------------
        # DETENER
        # ----------------------------------------------------

        if tecla == 32:

            self._detener_movimiento()

            print("[INTERFAZ] Movimiento detenido")

        # ----------------------------------------------------
        # TELEOPERACION
        # ----------------------------------------------------

        elif tecla == ord("m"):

            self._alternar_teleoperacion()

        # ----------------------------------------------------
        # EMERGENCIA
        # ----------------------------------------------------

        elif tecla == ord("x"):

            self._activar_emergencia()

        # ----------------------------------------------------
        # DESPEGUE
        # ----------------------------------------------------

        elif tecla == ord("t"):

            self._detener_movimiento()

            if self.emergencia_activa:

                print(
                    "[INTERFAZ] Despegue bloqueado "
                    "por emergencia."
                )

            elif not self.teleop_activo:

                print(
                    "[INTERFAZ] Activa primero "
                    "la teleoperacion con M."
                )

            elif self.dron.despegar():

                print("[INTERFAZ] Despegue solicitado")

        # ----------------------------------------------------
        # ATERRIZAJE
        # ----------------------------------------------------

        elif tecla == ord("g"):

            self._detener_movimiento()

            if self.dron.aterrizar():

                print("[INTERFAZ] Aterrizaje solicitado")

        # ----------------------------------------------------
        # MAPNET
        # ----------------------------------------------------

        elif tecla == ord("p"):

            self.mapnet_activo = not self.mapnet_activo

            print(
                "[INTERFAZ] MapNet:",
                "ACTIVADO" if self.mapnet_activo
                else "DESACTIVADO",
            )

        # ----------------------------------------------------
        # HUD
        # ----------------------------------------------------

        elif tecla == ord("h"):

            self.hud_visible = not self.hud_visible

            print(
                "[INTERFAZ] HUD:",
                "VISIBLE" if self.hud_visible
                else "OCULTO",
            )

        # ----------------------------------------------------
        # CERRAR
        # ----------------------------------------------------

        elif tecla == ord("q"):

            self._detener_movimiento()

            if self.dron.puede_estar_volando:

                print(
                    "[INTERFAZ] No se puede cerrar: "
                    "el dron podria estar en vuelo."
                )

            else:

                self.cerrar_solicitado = True

                print("[INTERFAZ] Cierre solicitado")

    # ========================================================
    # CONTROLES VISIBLES
    # ========================================================

    def _dibujar_controles(self, imagen):

        alto, ancho = imagen.shape[:2]

        escala = max(0.28, min(0.38, alto / 1250.0))

        if self.teleop_activo and not self.emergencia_activa:

            texto = (
                "MOV: W/S A/D R/F Z/C | "
                "M: TELEOP OFF | H: HUD | P: MAPNET | X: EMERG."
            )

        else:

            texto = (
                "M: TELEOP ON | H: HUD | P: MAPNET | "
                "X: EMERG. | T: DESPEGAR | G: ATERRIZAR | Q: SALIR"
            )

        if self.emergencia_activa:

            texto = (
                "EMERGENCIA ACTIVA | MOVIMIENTO BLOQUEADO | "
                "G: ATERRIZAR | Q: SALIR"
            )

        self._texto(
            imagen,
            texto,
            12,
            alto - 5,
            escala,
            color=(255, 255, 255),
        )

    # ========================================================
    # ACTUALIZACION PRINCIPAL
    # ========================================================

    def actualizar(
        self,
        frame,
        telemetria,
        mapnet_info=None,
    ):

        if self.cerrar_solicitado:
            return False

        imagen = self._preparar_frame(frame)

        self._actualizar_fps()

        # Estado superior: siempre visible.
        self._dibujar_estado(
            imagen,
            telemetria,
        )

        # HUD de telemetria.
        self._dibujar_hud(
            imagen,
            telemetria,
        )

        # Prediccion MapNet.
        self._dibujar_mapnet(
            imagen,
            mapnet_info,
        )

        # Controles: siempre visibles.
        self._dibujar_controles(imagen)

        cv2.imshow(
            NOMBRE_VENTANA,
            imagen,
        )

        tecla = cv2.waitKey(1)

        self._procesar_tecla(tecla)

        self._actualizar_movimiento()

        return not self.cerrar_solicitado

    # ========================================================
    # CIERRE
    # ========================================================

    def cerrar(self):

        self._detener_movimiento()

        if self.teleop_activo:

            self.dron.deshabilitar_sticks()

            self.teleop_activo = False

        cv2.destroyWindow(NOMBRE_VENTANA)

        print("[INTERFAZ] Ventana cerrada")