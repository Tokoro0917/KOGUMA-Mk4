"""充電器のケースの絵(charger_case_v1.png)。VTK で 3 つの向きから描き、横に並べる。
左: 組み立てた形を斜め上から。真ん中: 分けた形(下の箱・基板・ふた)。右: USB-C の側から。

使い方(リポジトリの一番上で。画面のない PC では xvfb-run を前に付ける):
  xvfb-run -a python3 mechanical/charger_case/render_charger_case.py
"""

import os

import cadquery as cq
import vtk

import charger_case as case

HERE = os.path.dirname(os.path.abspath(__file__))
WIDTH_PX = 900          # 1 つの絵の幅
HEIGHT_PX = 600         # 1 つの絵の高さ


def actor_from_shape(shape, color_rgb, lift_mm):
    """CadQuery の形を、VTK で描ける物(actor)にする。lift_mm だけ上にずらす(分けた形の絵のため)"""
    data = shape.val().toVtkPolyData(0.02, 0.2)
    mapper = vtk.vtkPolyDataMapper()
    mapper.SetInputData(data)
    actor = vtk.vtkActor()
    actor.SetMapper(mapper)
    actor.GetProperty().SetColor(color_rgb)
    actor.SetPosition(0, 0, lift_mm)
    return actor


def render_view(parts, camera_position, file_path):
    """parts = [(形, 色, ずらす量)] を、camera_position から見た絵にして PNG に書く"""
    renderer = vtk.vtkRenderer()
    renderer.SetBackground(1.0, 1.0, 1.0)
    for shape, color_rgb, lift_mm in parts:
        renderer.AddActor(actor_from_shape(shape, color_rgb, lift_mm))
    camera = renderer.GetActiveCamera()
    camera.SetFocalPoint(42.0, -18.0, 2.0)
    camera.SetPosition(*camera_position)
    camera.SetViewUp(0, 0, 1)
    renderer.ResetCamera()
    camera.Zoom(1.25)
    window = vtk.vtkRenderWindow()
    window.SetOffScreenRendering(1)
    window.SetSize(WIDTH_PX, HEIGHT_PX)
    window.AddRenderer(renderer)
    window.Render()
    grabber = vtk.vtkWindowToImageFilter()
    grabber.SetInput(window)
    grabber.Update()
    writer = vtk.vtkPNGWriter()
    writer.SetFileName(file_path)
    writer.SetInputConnection(grabber.GetOutputPort())
    writer.Write()


def main():
    tray = case.make_tray()
    lid = case.make_lid()
    board, usb, j2 = case.make_board()
    gray_dark = (0.45, 0.48, 0.50)
    gray_light = (0.70, 0.73, 0.75)
    green = (0.18, 0.49, 0.20)
    white = (0.95, 0.95, 0.95)
    silver = (0.75, 0.75, 0.75)
    assembled = [(tray, gray_dark, 0), (board, green, 0), (usb, silver, 0), (j2, white, 0), (lid, gray_light, 0)]
    exploded = [(tray, gray_dark, 0), (board, green, 12), (usb, silver, 12), (j2, white, 12), (lid, gray_light, 30)]
    views = [
        (assembled, (130.0, -110.0, 90.0)),     # 右下の手前の、斜め上から
        (exploded, (130.0, -120.0, 70.0)),
        (assembled, (-80.0, -70.0, 40.0)),      # USB-C の側(左)から
    ]
    paths = []
    for index, (parts, camera_position) in enumerate(views):
        path = os.path.join(HERE, f"_view{index}.png")
        render_view(parts, camera_position, path)
        paths.append(path)
    # 3 つの絵を横に並べて 1 つにする
    reader_list = []
    append = vtk.vtkImageAppend()
    append.SetAppendAxis(0)
    for path in paths:
        reader = vtk.vtkPNGReader()
        reader.SetFileName(path)
        reader.Update()
        reader_list.append(reader)
        append.AddInputConnection(reader.GetOutputPort())
    append.Update()
    out_path = os.path.join(HERE, f"charger_case_{case.VERSION}.png")
    writer = vtk.vtkPNGWriter()
    writer.SetFileName(out_path)
    writer.SetInputConnection(append.GetOutputPort())
    writer.Write()
    for path in paths:
        os.remove(path)
    print("書いた:", out_path)


if __name__ == "__main__":
    main()
