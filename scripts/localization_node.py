#!/usr/bin/env python3
"""
Nodo principal de localización visual para Parrot Bebop 2.

Responsabilidades:
    - Inicializar ROS y los módulos del sistema.
    - Recibir imágenes de la cámara del Bebop.
    - Mantener un búfer temporal para MapNet.
    - Ejecutar inferencia de forma asíncrona.
    - Gestionar teleoperación e interfaz gráfica.
    - Mostrar telemetría y pose estimada.

MapNet estima la pose de la cámara.
No controla el movimiento del dron.
"""
import os
import sys
import time
import threading

from collections import deque
from concurrent.futures import ThreadPoolExecutor



# ============================================================
# RUTA DE LOS MODULOS DEL PROYECTO
# ============================================================

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))

if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

# ============================================================
# IMPORTACIONES DEL PROYECTO
# ============================================================

from localization.bebop_ros import (
    conectar,
    LectorVideo,
    Dron
)

from localization.interface import Interfaz

from localization.mapnet import MapNetPredictor


# ============================================================
# CONFIGURACIÓN
# ============================================================

MAPNET_VERSION = "v3_1"

MAPNET_EXPERIMENT = "bebop_mapnet_baseline"

MAPNET_DEVICE = "auto"  # auto, cuda, cpu

FRECUENCIA_BUCLE = 60.0


# ============================================================
# CLASE PRINCIPAL
# ============================================================

class LocalizacionBebop:

    def __init__(self):

        print("\n========================================")
        print(" BEBOP VISUAL LOCALIZATION")
        print("========================================")

        self.activo = True

        self.rospy = None

        self.video = None
        self.dron = None
        self.interfaz = None

        self.predictor = None

        # ----------------------------------------------------
        # Estado de MapNet
        # ----------------------------------------------------

        self.mapnet_activo = False

        self.mapnet_info = None

        self.buffer_frames = deque(
            maxlen=21
        )

        self.ultimo_seq = None

        # ----------------------------------------------------
        # Ejecución asíncrona
        # ----------------------------------------------------

        self.executor = ThreadPoolExecutor(
            max_workers=1
        )

        self.future = None

        self.future_generation = 0

        self.generation = 0

        self.lock = threading.Lock()

        # ----------------------------------------------------
        # Inicializar ROS
        # ----------------------------------------------------

        print("\n[1/5] Inicializando ROS...")

        conectar()

        import rospy

        self.rospy = rospy

        # ----------------------------------------------------
        # Inicializar video
        # ----------------------------------------------------

        print("\n[2/5] Inicializando cámara...")

        self.video = LectorVideo()

        # ----------------------------------------------------
        # Inicializar dron
        # ----------------------------------------------------

        print("\n[3/5] Inicializando teleoperación...")

        self.dron = Dron()

        print("[DRON] Teleoperación desactivada por defecto.")

        # ----------------------------------------------------
        # Inicializar MapNet
        # ----------------------------------------------------

        print("\n[4/5] Inicializando MapNet...")

        self.predictor = MapNetPredictor(
            version=MAPNET_VERSION,
            experiment=MAPNET_EXPERIMENT,
            device=MAPNET_DEVICE
        )

        # ----------------------------------------------------
        # Inicializar interfaz
        # ----------------------------------------------------

        print("\n[5/5] Inicializando interfaz...")

        self.interfaz = Interfaz(self.dron)

        print("\n========================================")
        print("Sistema inicializado correctamente.")
        print("========================================\n")

        print("MapNet:", MAPNET_VERSION)
        print("Experimento:", MAPNET_EXPERIMENT)
        print("Dispositivo:", self.predictor.device)
        print("Steps:", self.predictor.steps)
        print("Skip:", self.predictor.skip)

    # ========================================================
    # GESTIÓN DEL BÚFER TEMPORAL
    # ========================================================

    def actualizar_buffer(self, frame, seq):
        """
        Mantiene 2*skip+1 imágenes consecutivas.

        Para steps=3 y skip=10:

            Imagen 0 -------- Imagen 10 -------- Imagen 20

        Si se detecta una pérdida de frames entre lecturas,
        se reinicia el búfer.
        """

        if frame is None:
            return

        if self.ultimo_seq is not None:

            # Evitar utilizar secuencias con frames perdidos.
            if seq != self.ultimo_seq + 1:

                self.buffer_frames.clear()

        self.buffer_frames.append(
            (seq, frame.copy())
        )

        self.ultimo_seq = seq

    # ========================================================
    # GENERAR CLIP PARA MAPNET
    # ========================================================

    def obtener_clip(self):
        """
        Selecciona las imágenes necesarias para MapNet.

        Retorna None si todavía no hay suficientes imágenes.
        """

        steps = self.predictor.steps
        skip = self.predictor.skip

        longitud = (steps - 1) * skip + 1

        if len(self.buffer_frames) < longitud:
            return None

        buffer = list(self.buffer_frames)

        inicio = len(buffer) - longitud

        indices = [
            inicio + i * skip
            for i in range(steps)
        ]

        clip = []

        for index in indices:

            clip.append(
                buffer[index][1].copy()
            )

        return clip

    # ========================================================
    # EJECUCIÓN ASÍNCRONA DE MAPNET
    # ========================================================

    def iniciar_inferencia(self):
        """
        Programa una inferencia si no existe otra en ejecución.

        El hilo principal nunca espera a que termine MapNet.
        """

        if not self.mapnet_activo:
            return

        if self.future is not None:
            return

        clip = self.obtener_clip()

        if clip is None:
            return

        self.future_generation = self.generation

        self.future = self.executor.submit(
            self.predictor.predecir,
            clip
        )

    # ========================================================
    # REVISAR RESULTADO DE INFERENCIA
    # ========================================================

    def revisar_inferencia(self):
        """
        Recupera el resultado cuando el worker termina.

        No bloquea el hilo principal.
        """

        if self.future is None:
            return

        if not self.future.done():
            return

        future = self.future

        generation = self.future_generation

        self.future = None

        try:

            resultado = future.result()

            # Descartar resultados de una sesión anterior
            # si MapNet fue desactivado o reactivado.
            if generation != self.generation:
                return

            if not self.mapnet_activo:
                return

            self.mapnet_info = resultado

            print(
                "[MapNet] Posición: "
                "({:.3f}, {:.3f}, {:.3f}) m".format(
                    *resultado["posicion"]
                )
            )

            print(
                "[MapNet] Inferencia: {:.2f} ms".format(
                    resultado["inferencia_ms"]
                )
            )

        except Exception as error:

            print(
                "[ERROR] Falló la inferencia MapNet:",
                error
            )

    # ========================================================
    # ACTIVAR / DESACTIVAR MAPNET
    # ========================================================

    def actualizar_estado_mapnet(self):
        """
        Detecta cambios realizados con la tecla P.
        """

        nuevo_estado = self.interfaz.mapnet_activo

        if nuevo_estado == self.mapnet_activo:
            return

        self.mapnet_activo = nuevo_estado

        self.generation += 1

        self.buffer_frames.clear()

        self.ultimo_seq = None

        self.mapnet_info = None

        if self.mapnet_activo:

            print("\n[MapNet] ACTIVADO")

            print(
                "Esperando {} imágenes consecutivas...".format(
                    (self.predictor.steps - 1)
                    * self.predictor.skip + 1
                )
            )

        else:

            print("\n[MapNet] DESACTIVADO")

    # ========================================================
    # BUCLE PRINCIPAL
    # ========================================================

    def ejecutar(self):

        rate = self.rospy.Rate(
            FRECUENCIA_BUCLE
        )

        frame_actual = None

        seq_actual = -1

        print("\nSistema en ejecución.")
        print("Presiona P para activar/desactivar MapNet.\n")

        try:

            while (
                self.activo
                and not self.rospy.is_shutdown()
            ):

                # --------------------------------------------
                # Leer cámara
                # --------------------------------------------

                frame, seq = self.video.leer()

                if frame is not None:

                    frame_actual = frame

                    # Procesar solamente frames nuevos.
                    if seq != seq_actual:

                        self.actualizar_buffer(
                            frame,
                            seq
                        )

                        seq_actual = seq

                # --------------------------------------------
                # Actualizar estado de MapNet
                # --------------------------------------------

                self.actualizar_estado_mapnet()

                # --------------------------------------------
                # Revisar inferencia anterior
                # --------------------------------------------

                self.revisar_inferencia()

                # --------------------------------------------
                # Programar nueva inferencia
                # --------------------------------------------

                self.iniciar_inferencia()

                # --------------------------------------------
                # Actualizar interfaz
                # --------------------------------------------

                if frame_actual is not None:

                    telemetria = self.dron.telemetria()

                    continuar = self.interfaz.actualizar(
                        frame_actual,
                        telemetria,
                        self.mapnet_info
                        if self.mapnet_activo
                        else None
                    )

                    if not continuar:

                        self.activo = False

                        break

                rate.sleep()

        except self.rospy.ROSInterruptException:

            print("\nInterrupción de ROS.")

        except KeyboardInterrupt:

            print("\nInterrupción del usuario.")

        finally:

            self.cerrar()

    # ========================================================
    # CIERRE DEL SISTEMA
    # ========================================================

    def cerrar(self):

        print("\n========================================")
        print("Cerrando sistema...")
        print("========================================")

        self.activo = False

        # ----------------------------------------------------
        # Detener teleoperación
        # ----------------------------------------------------

        if self.dron is not None:

            self.dron.detener()

        # ----------------------------------------------------
        # Detener video
        # ----------------------------------------------------

        if self.video is not None:

            self.video.detener()

        # ----------------------------------------------------
        # Cerrar interfaz
        # ----------------------------------------------------

        try:

            import cv2

            cv2.destroyAllWindows()

        except Exception:
            pass

        # ----------------------------------------------------
        # Cerrar worker
        # ----------------------------------------------------

        self.executor.shutdown(
            wait=False
        )

        # ----------------------------------------------------
        # Cerrar dron de forma segura
        # ----------------------------------------------------

        if self.dron is not None:

            if self.dron.puede_estar_volando:

                print(
                    "[ADVERTENCIA] El dron puede estar volando."
                )

                print(
                    "No se cerrará el controlador del dron."
                )

            else:

                cerrado = self.dron.cerrar()

                if cerrado:

                    print(
                        "Controlador del dron cerrado."
                    )

                else:

                    print(
                        "[ADVERTENCIA] No se pudo cerrar el controlador."
                    )

        print("Sistema finalizado.\n")


# ============================================================
# MAIN
# ============================================================

def main():

    sistema = None

    try:

        sistema = LocalizacionBebop()

        sistema.ejecutar()

    except Exception as error:

        print("\n[ERROR FATAL]")
        print(error)

        if sistema is not None:
            sistema.cerrar()

        return 1

    return 0


if __name__ == "__main__":

    sys.exit(main())