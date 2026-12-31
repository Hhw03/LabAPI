using System;
using System.IO;
using System.Diagnostics;
using System.Windows.Forms;
using System.Reflection;
[assembly: AssemblyTitle("LabAPI")]
[assembly: AssemblyProduct("LabAPI")]
[assembly: AssemblyVersion("3.0.4.0")]
class Launcher {
 [STAThread] static int Main(){
  try {
   string root=AppDomain.CurrentDomain.BaseDirectory;
   string app=Path.Combine(root,@"app\start.py");
   string exe=Path.Combine(root,@"runtime\pythonw.exe");
   if(!File.Exists(app)||!File.Exists(exe))throw new FileNotFoundException();
   var info=new ProcessStartInfo(exe,"-I -B -X utf8 \""+app+"\"");
   info.WorkingDirectory=root;
   info.UseShellExecute=false;
   info.CreateNoWindow=true;
   using(var proc=Process.Start(info)){
    if(proc.WaitForExit(1600) && proc.ExitCode!=0 && proc.ExitCode!=8)throw new Exception();
   }
   return 0;
  } catch(Exception){
   MessageBox.Show("请先完整解压 LabAPI 3.0。保留 app、runtime 和启动器在同一目录。","LabAPI",MessageBoxButtons.OK,MessageBoxIcon.Warning);
   return 1;
  }
 }
}
