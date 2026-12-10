color Display Background white
display depthcue off
axes location Off
display projection Orthographic

# ---- 风格：对应 Multiwfn 配套的 VMDrender.txt ----
color Name C tan
color change rgb tan 0.700000 0.560000 0.360000
material change mirror Opaque 0.15
material change outline Opaque 4.000000
material change outlinewidth Opaque 0.5
material change ambient Glossy 0.1
material change diffuse Glossy 0.600000
material change opacity Glossy 0.75
material change ambient Opaque 0.08
material change mirror Opaque 0.0
material change shininess Glossy 1.0
light 3 on

set isoval __ISOVAL__
mol new __CUBE__
mol modstyle 0 top CPK 0.800000 0.300000 22.000000 22.000000

# +相位
mol addrep top
mol modstyle 1 top Isosurface $isoval 0 0 0 1 1
mol modcolor 1 top ColorID 12
mol modmaterial 1 top Glossy

# -相位
mol addrep top
mol modstyle 2 top Isosurface -$isoval 0 0 0 1 1
mol modcolor 2 top ColorID 22
mol modmaterial 2 top Glossy

# 注意：display resetview 会清空 rotate_matrix，必须放在旋转之前
display resetview
__ROTATE__
__TRANSLATE__
__SCALE__
render Tachyon vmdscene.dat
quit
