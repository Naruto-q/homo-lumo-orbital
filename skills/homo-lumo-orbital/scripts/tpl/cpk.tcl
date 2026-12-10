color Display Background white
display depthcue off
axes location Off
display projection Orthographic

# 只出 CPK，用来量内容包围盒、做居中和裁切
mol new __CUBE__
mol modstyle 0 top CPK 0.800000 0.300000 22.000000 22.000000

# 注意：display resetview 会清空 rotate_matrix，必须放在旋转之前
display resetview
__ROTATE__
__TRANSLATE__
__SCALE__
render Tachyon vmdscene.dat
quit
