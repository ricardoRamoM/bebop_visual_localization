#!/usr/bin/env python3
"""
Inferencia MapNet para Parrot Bebop 2.

Arquitectura:
    ResNet-34 -> PoseNet -> MapNet

Los parámetros del experimento se leen desde su archivo INI.
Las estadísticas se cargan desde la carpeta de la versión.
"""

from pathlib import Path
import configparser
import time

import cv2
import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

from PIL import Image
from torchvision import models, transforms


# ============================================================
# RUTAS
# ============================================================

PACKAGE_DIR = Path(__file__).resolve().parents[2]
MODELS_DIR = PACKAGE_DIR / "models"


# ============================================================
# ARQUITECTURA POSENET
# ============================================================

class PoseNet(nn.Module):

    def __init__(self, feature_extractor, droprate=0.5,
                 pretrained=False, feat_dim=2048):

        super(PoseNet, self).__init__()

        self.droprate = droprate
        self.feature_extractor = feature_extractor

        self.feature_extractor.avgpool = nn.AdaptiveAvgPool2d(1)

        fe_out_planes = self.feature_extractor.fc.in_features

        self.feature_extractor.fc = nn.Linear(
            fe_out_planes, feat_dim
        )

        self.fc_xyz = nn.Linear(feat_dim, 3)
        self.fc_wpqr = nn.Linear(feat_dim, 3)

        if pretrained:
            init_modules = [
                self.feature_extractor.fc,
                self.fc_xyz,
                self.fc_wpqr
            ]
        else:
            init_modules = self.modules()

        for module in init_modules:

            if isinstance(module, (nn.Conv2d, nn.Linear)):

                nn.init.kaiming_normal_(module.weight.data)

                if module.bias is not None:
                    nn.init.constant_(module.bias.data, 0)

    def forward(self, x):

        x = self.feature_extractor(x)
        x = F.relu(x)

        if self.droprate > 0:
            x = F.dropout(
                x,
                p=self.droprate,
                training=self.training
            )

        xyz = self.fc_xyz(x)
        wpqr = self.fc_wpqr(x)

        return torch.cat((xyz, wpqr), dim=1)


# ============================================================
# ARQUITECTURA MAPNET
# ============================================================

class MapNet(nn.Module):

    def __init__(self, mapnet):

        super(MapNet, self).__init__()
        self.mapnet = mapnet

    def forward(self, x):

        shape = x.size()

        x = x.view(-1, *shape[2:])

        poses = self.mapnet(x)

        return poses.view(shape[0], shape[1], -1)


# ============================================================
# CONVERSIÓN DE ORIENTACIÓN
# ============================================================

def qexp(q):
    """
    Convierte la representación logarítmica de orientación
    a un cuaternión (qw, qx, qy, qz).
    """

    q = np.asarray(q, dtype=np.float64)

    norm = np.linalg.norm(q)

    quaternion = np.concatenate((
        [np.cos(norm)],
        np.sinc(norm / np.pi) * q
    ))

    return quaternion.astype(np.float32)


# ============================================================
# CLASE PRINCIPAL
# ============================================================

class MapNetPredictor:

    def __init__(
        self,
        version,
        experiment,
        device="auto"
    ):

        print("\n========================================")
        print("Inicializando MapNet")
        print("========================================")

        # ----------------------------------------------------
        # Selección de versión y experimento
        # ----------------------------------------------------

        self.version = version
        self.experiment = experiment

        self.version_dir = MODELS_DIR / version
        self.experiment_dir = self.version_dir / experiment

        self.config_path = (
            self.experiment_dir / (experiment + ".ini")
        )

        self.checkpoint_path = (
            self.experiment_dir / "best_model.pth.tar"
        )

        self.rgb_stats_path = self.version_dir / "stats.txt"
        self.pose_stats_path = self.version_dir / "pose_stats.txt"

        # ----------------------------------------------------
        # Validar archivos
        # ----------------------------------------------------

        archivos = [
            self.config_path,
            self.checkpoint_path,
            self.rgb_stats_path,
            self.pose_stats_path
        ]

        for archivo in archivos:

            if not archivo.is_file():

                raise FileNotFoundError(
                    "No se encontró el archivo: {}".format(archivo)
                )

        # ----------------------------------------------------
        # Leer configuración INI
        # ----------------------------------------------------

        self.config = configparser.ConfigParser()

        if not self.config.read(str(self.config_path)):

            raise RuntimeError(
                "No se pudo leer: {}".format(self.config_path)
            )

        if not self.config.has_section("training"):
            raise ValueError("Falta la sección [training] del INI.")

        if not self.config.has_section("hyperparameters"):
            raise ValueError(
                "Falta la sección [hyperparameters] del INI."
            )

        training = self.config["training"]
        hyper = self.config["hyperparameters"]

        self.seed = training.getint("seed")

        self.dropout = hyper.getfloat("dropout")
        self.steps = hyper.getint("steps")
        self.skip = hyper.getint("skip")

        self.variable_skip = hyper.getboolean("variable_skip")
        self.real = hyper.getboolean("real")

        if self.steps < 1:
            raise ValueError("steps debe ser positivo.")

        if self.skip < 1:
            raise ValueError("skip debe ser positivo.")

        if self.dropout < 0 or self.dropout >= 1:
            raise ValueError("dropout debe estar entre 0 y 1.")

        # La inferencia en vivo inicial implementa clips
        # con separación temporal fija.
        if self.variable_skip:
            raise NotImplementedError(
                "Este módulo todavía no implementa variable_skip."
            )

        if self.real:
            raise NotImplementedError(
                "Este módulo está preparado para real=no."
            )

        print("Versión:", self.version)
        print("Experimento:", self.experiment)
        print("Seed:", self.seed)
        print("Dropout:", self.dropout)
        print("Steps:", self.steps)
        print("Skip:", self.skip)

        # ----------------------------------------------------
        # Seleccionar dispositivo
        # ----------------------------------------------------

        if device == "auto":

            self.device = torch.device(
                "cuda" if torch.cuda.is_available() else "cpu"
            )

        else:

            self.device = torch.device(device)

        if self.device.type == "cuda" and not torch.cuda.is_available():
            raise RuntimeError("CUDA fue solicitado, pero no está disponible.")

        print("Dispositivo:", self.device)

        torch.backends.cudnn.allow_tf32 = False
        torch.backends.cuda.matmul.allow_tf32 = False

        # ----------------------------------------------------
        # Cargar estadísticas
        # ----------------------------------------------------

        rgb_stats = np.loadtxt(
            self.rgb_stats_path,
            dtype=np.float64
        )

        pose_stats = np.loadtxt(
            self.pose_stats_path,
            dtype=np.float64
        )

        if rgb_stats.shape != (2, 3):
            raise ValueError("stats.txt debe tener forma (2, 3).")

        if pose_stats.shape != (2, 3):
            raise ValueError("pose_stats.txt debe tener forma (2, 3).")

        if not np.all(np.isfinite(rgb_stats)):
            raise ValueError("stats.txt contiene valores no finitos.")

        if not np.all(np.isfinite(pose_stats)):
            raise ValueError("pose_stats.txt contiene valores no finitos.")

        self.rgb_mean = rgb_stats[0]
        self.rgb_std = np.sqrt(rgb_stats[1])

        self.pose_mean = pose_stats[0]
        self.pose_std = pose_stats[1]

        if np.any(self.rgb_std <= 0):
            raise ValueError("Desviación RGB no válida.")

        if np.any(self.pose_std <= 0):
            raise ValueError("Desviación de posición no válida.")

        # ----------------------------------------------------
        # Preprocesamiento
        # ----------------------------------------------------

        self.transform = transforms.Compose([

            transforms.Resize(256),

            transforms.ToTensor(),

            transforms.Normalize(
                mean=self.rgb_mean.tolist(),
                std=self.rgb_std.tolist()
            )

        ])

        # ----------------------------------------------------
        # Construir arquitectura
        # ----------------------------------------------------

        feature_extractor = models.resnet34(weights=None)

        posenet = PoseNet(
            feature_extractor,
            droprate=self.dropout,
            pretrained=False
        )

        self.model = MapNet(mapnet=posenet)

        # ----------------------------------------------------
        # Cargar checkpoint
        # ----------------------------------------------------

        print("Cargando checkpoint:", self.checkpoint_path)

        try:

            checkpoint = torch.load(
                str(self.checkpoint_path),
                map_location="cpu",
                weights_only=False
            )

        except TypeError:

            checkpoint = torch.load(
                str(self.checkpoint_path),
                map_location="cpu"
            )

        if "model_state_dict" not in checkpoint:

            raise KeyError(
                "El checkpoint no contiene model_state_dict."
            )

        self.model.load_state_dict(
            checkpoint["model_state_dict"],
            strict=True
        )

        self.model.to(self.device)
        self.model.eval()

        print("Checkpoint cargado correctamente.")
        print("MapNet inicializado.")
        print("========================================\n")

    # ========================================================
    # PREPROCESAMIENTO
    # ========================================================

    def _preprocesar_imagen(self, frame):

        if frame is None:
            raise ValueError("La imagen es None.")

        if not isinstance(frame, np.ndarray):
            raise TypeError("Se esperaba una imagen numpy.ndarray.")

        if frame.ndim != 3 or frame.shape[2] != 3:
            raise ValueError("La imagen debe tener tres canales BGR.")

        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

        image = Image.fromarray(rgb)

        return self.transform(image)

    # ========================================================
    # INFERENCIA
    # ========================================================

    def predecir(self, frames):
        """
        Recibe un clip de self.steps imágenes BGR.

        Las imágenes deben estar ordenadas temporalmente
        y separadas según el parámetro skip del experimento.

        Retorna la predicción correspondiente a la imagen central.
        """

        if not isinstance(frames, (list, tuple)):
            raise TypeError("frames debe ser una lista o tupla.")

        if len(frames) != self.steps:

            raise ValueError(
                "Se esperaban {} imágenes y se recibieron {}."
                .format(self.steps, len(frames))
            )

        # ----------------------------------------------------
        # Preprocesamiento
        # ----------------------------------------------------

        images = [
            self._preprocesar_imagen(frame)
            for frame in frames
        ]

        clip = torch.stack(images, dim=0)

        clip = clip.unsqueeze(0).to(self.device)

        # ----------------------------------------------------
        # Inferencia
        # ----------------------------------------------------

        if self.device.type == "cuda":
            torch.cuda.synchronize(self.device)

        start_time = time.perf_counter()

        with torch.inference_mode():
            output = self.model(clip)

        if self.device.type == "cuda":
            torch.cuda.synchronize(self.device)

        inference_ms = (
            time.perf_counter() - start_time
        ) * 1000.0

        # ----------------------------------------------------
        # Predicción central
        # ----------------------------------------------------

        output = output[0].detach().cpu().numpy()

        center_pose = output[self.steps // 2]

        # ----------------------------------------------------
        # Desnormalizar posición
        # ----------------------------------------------------

        position = (
            center_pose[:3] * self.pose_std
        ) + self.pose_mean

        # ----------------------------------------------------
        # Convertir orientación
        # ----------------------------------------------------

        quaternion_wxyz = qexp(center_pose[3:])

        quaternion_xyzw = (
            quaternion_wxyz[1],
            quaternion_wxyz[2],
            quaternion_wxyz[3],
            quaternion_wxyz[0]
        )

        return {

            "posicion": tuple(
                float(x) for x in position
            ),

            "orientacion": tuple(
                float(x) for x in quaternion_xyzw
            ),

            "inferencia_ms": float(inference_ms)

        }

    # ========================================================
    # INFORMACIÓN DEL EXPERIMENTO
    # ========================================================

    def informacion(self):

        return {

            "version": self.version,
            "experimento": self.experiment,
            "checkpoint": str(self.checkpoint_path),
            "dispositivo": str(self.device),
            "dropout": self.dropout,
            "steps": self.steps,
            "skip": self.skip,
            "seed": self.seed

        }