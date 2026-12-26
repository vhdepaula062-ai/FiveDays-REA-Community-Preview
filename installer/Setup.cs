using System;
using System.IO;
using System.IO.Compression;
using System.Net;
using System.Security.Cryptography;
using System.Reflection;
using System.Linq;
using System.Collections.Generic;
using System.Web.Script.Serialization;
using System.Diagnostics;
using System.ComponentModel;
using System.Drawing;
using System.Windows.Forms;

namespace FiveDaysCommunitySetup {
    public sealed class ModelItem {
        public string id {get;set;} public string name {get;set;} public string file {get;set;}
        public long bytes {get;set;} public string sha {get;set;} public string url {get;set;}
        public string kind {get;set;} public string note {get;set;}
    }
    static class Program {
        public const string ModelSha="cc324af070c2ecbfd324a30884d2f951a7ff756aba85cb811a6ec436933bb046";
        public const string RuntimeSha="3b6f60586da145371cea04ed3a1d02dea58122b4cc33a5885e304194663d7b13";
        public const string AppSha="f3f280392bf1d57b5c2159381ddac1c70dc6e72e04cea2d130a8fd41edfae5f3";
        public const string AppName="FiveDays Community Preview.exe";
        public const string ModelName="qwen2.5-coder-1.5b-instruct-q4_k_m.gguf";
        static readonly string ExpectedAppSha=AppSha.Replace(" ","");
        static readonly string ModelUrl="https://huggingface.co/Qwen/Qwen2.5-Coder-1.5B-Instruct-GGUF/resolve/main/"+ModelName;
        static readonly string RuntimeUrl="https://github.com/ggml-org/llama.cpp/releases/download/b10661/llama-b10661-bin-win-cpu-x64.zip";
        public static ModelItem[] Models(){
            using(var stream=Assembly.GetExecutingAssembly().GetManifestResourceStream("FiveDaysModels"))
            using(var reader=new StreamReader(stream))return new JavaScriptSerializer().Deserialize<ModelItem[]>(reader.ReadToEnd());
        }
        public static string ModelRoot(string root,string selected){return String.IsNullOrWhiteSpace(selected)?Path.Combine(root,"local-models"):Path.GetFullPath(selected);}
        public static string InstalledPath(string root,ModelItem m,string selected=null){return Path.Combine(ModelRoot(root,selected),m.kind=="embedding"?"embedding":"models",m.file);}
        static string ValidateModelRoot(string root,string selected){
            string p=ModelRoot(root,selected);if(Path.GetPathRoot(p).Equals(p,StringComparison.OrdinalIgnoreCase))throw new IOException("Escolha uma pasta dedicada para os modelos.");
            Directory.CreateDirectory(p);
            for(var d=new DirectoryInfo(p);d!=null;d=d.Parent)if((d.Attributes&FileAttributes.ReparsePoint)!=0)throw new IOException("Destino de modelos redirecionado.");
            return p;
        }
        public static string FoundPath(string folder,ModelItem m){
            string group=m.kind=="embedding"?"embedding":"models";
            var roots=new List<string>(); if(!String.IsNullOrWhiteSpace(folder))roots.Add(folder);
            roots.Add(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"FiveDaysCommunity-0.2.2","local-models"));
            roots.Add(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"FiveDaysCommunity-0.2.1","local-models"));
            roots.Add(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"FiveDaysCommunity-0.2","local-models"));
            foreach(var root in roots)foreach(var path in new[]{Path.Combine(root,m.file),Path.Combine(root,group,m.file),Path.Combine(root,"local-models",group,m.file)})
                if(File.Exists(path))return path;
            return null;
        }
        static readonly string[] PreviousAppHashes={
            "fb0b9b327b0fdfa26491d3459c9b2dce40fa0becaf8811ecb4a1ec8e5d635819",
            "d93bf33520973db5dc488961034892d7c116889d09d310e48fc7b4ad259fada0",
            "c8b53fb873bf88145c2094ab80c19b5522af81db3416bf7c252fa10ecd8c8502",
            "4627e41e52293555a8c340a9f244a198750021569af969b40a2c77cf1ed8ccf6"
        };
        static bool PlainPath(string root,string app){
            var dir=new DirectoryInfo(root);
            while(dir!=null){if((dir.Attributes&FileAttributes.ReparsePoint)!=0)return false;dir=dir.Parent;}
            return (File.GetAttributes(app)&FileAttributes.ReparsePoint)==0;
        }
        public static bool CanUpgrade(string root){
            try{
                root=Path.GetFullPath(root);
                string app=Path.Combine(root,AppName);
                return !Path.GetPathRoot(root).Equals(root,StringComparison.OrdinalIgnoreCase)&&File.Exists(app)&&PlainPath(root,app)&&PreviousAppHashes.Contains(HashFile(app));
            }catch{return false;}
        }
        public static string DefaultInstallFolder(){
            string home=Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
            foreach(string version in new[]{"0.2.3","0.2.2","0.2.1","0.2"}){
                string path=Path.Combine(home,"FiveDaysCommunity-"+version);
                if(CanUpgrade(path))return path;
            }
            return Path.Combine(home,"FiveDaysCommunity-0.2.4");
        }
        public static string Upgrade(string root,Action<int,string> progress){
            root=Path.GetFullPath(root);
            if(!CanUpgrade(root))throw new IOException("Instalacao anterior nao reconhecida; nenhum aplicativo foi substituido.");
            string app=Path.Combine(root,AppName);
            string prior=HashFile(app);
            string nonce=Guid.NewGuid().ToString("N");
            string stage=Path.Combine(root,"FiveDays-update-"+nonce+".stage");
            string backup=Path.Combine(root,"FiveDays-previous-"+nonce+".bak");
            progress(5,"Conferindo pacote e versao anterior...");
            VerifyPayload();
            using(var stream=Payload())using(var z=new ZipArchive(stream,ZipArchiveMode.Read))
            using(var es=z.GetEntry(AppName).Open())using(var f=new FileStream(stage,FileMode.CreateNew))es.CopyTo(f);
            if(HashFile(stage)!=ExpectedAppSha||HashFile(app)!=prior||!CanUpgrade(root))throw new IOException("Hash alterado. Atualizacao nao aplicada.");
            progress(80,"Substituindo somente o aplicativo; mantenha o FiveDays fechado.");
            File.Replace(stage,app,backup);
            if(HashFile(app)!=ExpectedAppSha||HashFile(backup)!=prior){
                File.Replace(backup,app,Path.Combine(root,"FiveDays-failed-"+nonce+".bak"));
                throw new IOException("Validacao falhou; aplicativo anterior restaurado.");
            }
            progress(100,"Atualizado; backup do EXE anterior preservado. Modelos e dados intactos.");
            return app;
        }
        static string Hash(Stream s){ using(var h=SHA256.Create()) return BitConverter.ToString(h.ComputeHash(s)).Replace("-","").ToLowerInvariant(); }
        static string HashFile(string s){using(var f=File.OpenRead(s))return Hash(f);}
        static Stream Payload(){var s=Assembly.GetExecutingAssembly().GetManifestResourceStream("FiveDaysPayload");if(s==null)throw new IOException("Pacote interno ausente.");return s;}
        static string SafeTarget(string root,string name){
            root=Path.GetFullPath(root).TrimEnd(Path.DirectorySeparatorChar)+Path.DirectorySeparatorChar;
            if(String.IsNullOrWhiteSpace(name)||Path.IsPathRooted(name)||name.IndexOf(':')>=0)throw new IOException("Caminho inválido no pacote.");
            string full=Path.GetFullPath(Path.Combine(root,name.Replace('/',Path.DirectorySeparatorChar)));
            if(!full.StartsWith(root,StringComparison.OrdinalIgnoreCase))throw new IOException("Arquivo fora da pasta de instalação.");
            return full;
        }
        static void Extract(ZipArchive z,string root){
            foreach(var e in z.Entries){
                string dest=SafeTarget(root,e.FullName);
                if(String.IsNullOrEmpty(e.Name)){Directory.CreateDirectory(dest);continue;}
                Directory.CreateDirectory(Path.GetDirectoryName(dest));
                if(File.Exists(dest)){
                    using(var es=e.Open())if(!String.Equals(Hash(es),HashFile(dest),StringComparison.OrdinalIgnoreCase))throw new IOException("Arquivo existente diferente: "+e.Name+". Escolha outra pasta para preservar seus arquivos.");
                    continue;
                }
                using(var es=e.Open())using(var f=new FileStream(dest,FileMode.CreateNew))es.CopyTo(f);
            }
        }
        static void Download(string url,string path,string sha,Action<int,string> progress,int lo,int hi){
            if(File.Exists(path)){
                if(HashFile(path)!=sha)throw new IOException("Arquivo existente com hash diferente: "+Path.GetFileName(path)+". Escolha outra pasta.");
                progress(hi,"Arquivo existente verificado: "+Path.GetFileName(path));return;
            }
            string part=path+".part";
            if(File.Exists(part))throw new IOException("Download anterior incompleto. Preserve o arquivo .part e escolha outra pasta ou mova-o manualmente.");
            Directory.CreateDirectory(Path.GetDirectoryName(path));
            var req=(HttpWebRequest)WebRequest.Create(url);
            req.Timeout=300000;req.ReadWriteTimeout=300000;req.AllowAutoRedirect=true;req.UserAgent="FiveDays-Community-Setup/0.1";
            using(var res=(HttpWebResponse)req.GetResponse()){
                if(res.ResponseUri.Scheme!="https")throw new IOException("Redirecionamento não HTTPS.");
                using(var input=res.GetResponseStream())using(var output=new FileStream(part,FileMode.CreateNew)){
                    byte[] buf=new byte[1024*1024];long total=0;int n;DateTime last=DateTime.MinValue;
                    while((n=input.Read(buf,0,buf.Length))>0){
                        output.Write(buf,0,n);total+=n;
                        if((DateTime.UtcNow-last).TotalMilliseconds>=250){
                            int percent=res.ContentLength>0?lo+(int)Math.Min(hi-lo,(double)total/res.ContentLength*(hi-lo)):lo;
                            progress(percent,String.Format("Baixando {0}: {1:F0} MB",Path.GetFileName(path),total/1000000.0));last=DateTime.UtcNow;
                        }
                    }
                }
            }
            progress(hi-1,"Conferindo SHA-256 de "+Path.GetFileName(path)+"...");
            if(HashFile(part)!=sha)throw new IOException("Hash não corresponde à fonte oficial. O arquivo parcial foi preservado.");
            File.Move(part,path);progress(hi,"Arquivo verificado.");
        }
        static void VerifyPayload(){
            using(var stream=Payload())using(var z=new ZipArchive(stream,ZipArchiveMode.Read)){
                var e=z.GetEntry(AppName);if(e==null)throw new IOException("Aplicativo ausente.");
                using(var app=e.Open())if(Hash(app)!=ExpectedAppSha)throw new IOException("Hash interno inesperado.");
                foreach(var entry in z.Entries)SafeTarget(Path.GetTempPath(),entry.FullName);
            }
        }
        public static string Install(string root,string source,string[] ids,bool contribute,Action<int,string> progress,string modelRoot=null){
            if(!Environment.Is64BitOperatingSystem)throw new IOException("Esta prévia requer Windows x64.");
            root=Path.GetFullPath(root);
            if(Path.GetPathRoot(root).Equals(root,StringComparison.OrdinalIgnoreCase))throw new IOException("Escolha uma pasta dedicada, não a raiz do disco.");
            var choices=Models().Where(m=>ids.Contains(m.id)).ToArray();
            if(choices.Length!=ids.Length||ids.Distinct().Count()!=ids.Length||choices.Length==0)throw new IOException("Seleção inválida.");
            string dest=ValidateModelRoot(root,modelRoot);
            var needed=choices.Where(m=>!File.Exists(InstalledPath(root,m,dest))).Sum(m=>m.bytes);
            var drive=new DriveInfo(Path.GetPathRoot(dest));if(drive.AvailableFreeSpace<needed)throw new IOException("Espaço insuficiente no destino dos modelos.");
            var appDrive=new DriveInfo(Path.GetPathRoot(root));if(appDrive.AvailableFreeSpace<1000000000L)throw new IOException("Espaço insuficiente para aplicativo e runtime.");
            Directory.CreateDirectory(root);progress(1,"Conferindo pacote interno...");
            VerifyPayload();
            using(var stream=Payload())using(var z=new ZipArchive(stream,ZipArchiveMode.Read))Extract(z,root);
            string local=Path.Combine(root,"local-models"),runtime=Path.Combine(local,"runtime");
            for(int i=0;i<choices.Length;i++){
                var m=choices[i];string model=InstalledPath(root,m,dest),found=FoundPath(source,m);
                if(!File.Exists(model)&&found!=null&&File.Exists(found)){
                    if(HashFile(found)!=m.sha)throw new IOException("Arquivo localizado com hash diferente: "+m.file);
                    Directory.CreateDirectory(Path.GetDirectoryName(model));File.Copy(found,model,false);
                }
                Download(m.url,model,m.sha,progress,5+77*i/choices.Length,5+77*(i+1)/choices.Length);
            }
            string runtimeZip=Path.Combine(local,"llama-b10661-bin-win-cpu-x64.zip");
            Download(RuntimeUrl,runtimeZip,RuntimeSha,progress,82,94);
            // Use a separate staging directory and never overwrite an existing runtime.
            if(!Directory.Exists(runtime)){
                string stage=Path.Combine(local,"runtime-staging-"+Guid.NewGuid().ToString("N"));
                Directory.CreateDirectory(stage);
                using(var z=ZipFile.OpenRead(runtimeZip))Extract(z,stage);
                var matches=Directory.GetFiles(stage,"llama-server.exe",SearchOption.AllDirectories);
                if(matches.Length!=1)throw new IOException("Estrutura inesperada do runtime; extração preservada.");
                var parent=Path.GetDirectoryName(matches[0]);
                Directory.Move(parent,runtime);
                File.WriteAllText(Path.Combine(runtime,".fivedays-runtime-sha256"),RuntimeSha);
            }else{
                string marker=Path.Combine(runtime,".fivedays-runtime-sha256");
                if(!File.Exists(marker)||File.ReadAllText(marker).Trim()!=RuntimeSha)throw new IOException("Runtime já existente não foi criado por este instalador; selecione outra pasta.");
            }
            string appPath=Path.Combine(root,AppName);
            if(!File.Exists(Path.Combine(runtime,"llama-server.exe"))||choices.Any(m=>HashFile(InstalledPath(root,m,dest))!=m.sha)||HashFile(appPath)!=ExpectedAppSha)throw new IOException("Verificação final de arquivos falhou.");
            if(!String.IsNullOrWhiteSpace(modelRoot)){
                string data=Path.Combine(root,"local-data");Directory.CreateDirectory(data);
                string pref=Path.Combine(data,"model-location.json");
                if(File.Exists(pref))throw new IOException("Preferência de modelos existente; use o aplicativo para trocar o destino.");
                File.WriteAllText(pref,new JavaScriptSerializer().Serialize(new {directory=dest}));
            }
            if(contribute){
                string data=Path.Combine(root,"local-data");Directory.CreateDirectory(data);
                string pref=Path.Combine(data,"contribution-preference.json");
                if(!File.Exists(pref))File.WriteAllText(pref,new JavaScriptSerializer().Serialize(new {voluntary_examples=true,automatic_collection=false,automatic_upload=false}));
            }
            progress(100,"Instalação preparada e hashes conferidos.");
            return appPath;
        }
        public static string InstallAppOnly(string root,Action<int,string> progress){
            if(!Environment.Is64BitOperatingSystem)throw new IOException("Esta edição requer Windows x64.");
            root=Path.GetFullPath(root);
            if(String.Equals(Path.GetPathRoot(root),root,StringComparison.OrdinalIgnoreCase))throw new IOException("Escolha ou crie uma pasta dedicada, não a raiz do disco.");
            for(var dir=new DirectoryInfo(root);dir!=null;dir=dir.Parent)
                if(dir.Exists&&(dir.Attributes&FileAttributes.ReparsePoint)!=0)throw new IOException("Escolha uma pasta sem redirecionamentos.");
            string app=Path.Combine(root,AppName);
            if(CanUpgrade(root))return Upgrade(root,progress);
            if(File.Exists(app)){
                if(!PlainPath(root,app)||HashFile(app)!=ExpectedAppSha)throw new IOException("Aplicativo existente desconhecido. Escolha outra pasta; nenhum arquivo foi alterado.");
                progress(100,"FiveDays já está instalado nesta pasta. Dados e modelos preservados.");return app;
            }
            if(Directory.Exists(root)&&Directory.EnumerateFileSystemEntries(root).Any())throw new IOException("Escolha ou crie uma pasta vazia dedicada ao FiveDays.");
            if(new DriveInfo(Path.GetPathRoot(root)).AvailableFreeSpace<100000000L)throw new IOException("Libere pelo menos 100 MB no disco escolhido.");
            progress(10,"Verificando pacote interno...");VerifyPayload();
            Directory.CreateDirectory(root);
            progress(50,"Instalando o aplicativo...");
            using(var stream=Payload())using(var z=new ZipArchive(stream,ZipArchiveMode.Read))Extract(z,root);
            if(!File.Exists(app)||!PlainPath(root,app)||HashFile(app)!=ExpectedAppSha)throw new IOException("Falha na verificação do aplicativo instalado.");
            progress(100,"Pronto! Os modelos serão escolhidos no próprio FiveDays.");return app;
        }
        [STAThread] static void Main(string[] args){
            if(args.Length==1&&args[0]=="--self-test"){
                try{VerifyPayload();if(Models().Length!=5||Models().Sum(m=>m.bytes)!=12589000000L)Environment.Exit(5);try{SafeTarget(Path.GetTempPath(),"../outside");Environment.Exit(4);}catch(IOException){} Environment.Exit(0);}
                catch{Environment.Exit(3);}
            }
            bool uiTest=args.Length==1&&args[0]=="--ui-self-test";
            try{
                Application.EnableVisualStyles();Application.SetCompatibleTextRenderingDefault(false);
                if(uiTest){using(var w=new SetupWindow()){var h=w.Handle;if(h==IntPtr.Zero||w.Controls.Count<7)Environment.Exit(6);}Environment.Exit(0);}
                Application.Run(new SetupWindow());
            }catch(Exception e){
                if(uiTest)Environment.Exit(7);
                string log=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"FiveDaysCommunitySetup","setup-error.log");
                try{Directory.CreateDirectory(Path.GetDirectoryName(log));File.AppendAllText(log,DateTime.Now.ToString("s")+" "+e.ToString()+Environment.NewLine);}catch{}
                MessageBox.Show("Não foi possível abrir o instalador. "+e.Message+"\r\n\r\nDiagnóstico: "+log,"FiveDays - instalação",MessageBoxButtons.OK,MessageBoxIcon.Error);
                Environment.Exit(1);
            }
        }
    }
    class SetupWindow:Form{
        readonly TextBox folder=new TextBox();readonly Button browse=new Button(),install=new Button(),open=new Button();
        readonly Label state=new Label();readonly ProgressBar progress=new ProgressBar();readonly BackgroundWorker worker=new BackgroundWorker();
        string appPath;
        public SetupWindow(){
            Text="FiveDays REA - Instalação rápida";ClientSize=new Size(650,318);MinimumSize=new Size(666,357);FormBorderStyle=FormBorderStyle.FixedDialog;MaximizeBox=false;StartPosition=FormStartPosition.CenterScreen;
            BackColor=Color.FromArgb(16,24,32);ForeColor=Color.White;Font=new Font("Segoe UI",10);
            var title=new Label(){Text="FiveDays REA",Font=new Font("Segoe UI",25,FontStyle.Bold),ForeColor=Color.FromArgb(102,222,238),AutoSize=true,Location=new Point(24,18)};
            var desc=new Label(){Text="Instalação rápida · Community Preview 0.2.4\r\nEscolha uma pasta dedicada. Os modelos serão escolhidos no aplicativo.",Location=new Point(27,67),Size=new Size(594,49)};
            folder.SetBounds(27,128,464,29);folder.ReadOnly=true;folder.Text=Program.DefaultInstallFolder();
            browse.Text="Escolher pasta";browse.SetBounds(502,126,120,32);browse.Click+=(a,b)=>{using(var d=new FolderBrowserDialog()){d.Description="Escolha o disco e crie ou selecione a pasta dedicada ao FiveDays.";d.ShowNewFolderButton=true;if(Directory.Exists(folder.Text))d.SelectedPath=folder.Text;if(d.ShowDialog()==DialogResult.OK){folder.Text=d.SelectedPath;UpdateLabel();}}};
            progress.SetBounds(27,178,595,14);state.Text="Nenhum modelo será baixado durante a instalação.";state.SetBounds(27,202,595,50);
            install.Text="Instalar e abrir";install.SetBounds(27,265,210,36);install.Click+=(a,b)=>BeginInstall();
            open.Text="Abrir FiveDays";open.SetBounds(248,265,160,36);open.Enabled=false;open.Click+=(a,b)=>OpenFiveDays();
            Controls.AddRange(new Control[]{title,desc,folder,browse,progress,state,install,open});
            worker.WorkerReportsProgress=true;
            worker.DoWork+=(a,b)=>{string root=(string)b.Argument;b.Result=Program.InstallAppOnly(root,(n,msg)=>worker.ReportProgress(n,msg));};
            worker.ProgressChanged+=(a,b)=>{progress.Value=Math.Max(0,Math.Min(100,b.ProgressPercentage));state.Text=(string)b.UserState;};
            worker.RunWorkerCompleted+=(a,b)=>{folder.Enabled=browse.Enabled=install.Enabled=true;if(b.Error!=null){state.Text="Falha: "+b.Error.Message;return;}appPath=(string)b.Result;progress.Value=100;state.Text="Instalação concluída. Abrindo FiveDays...";open.Enabled=true;OpenFiveDays();};
            FormClosing+=(a,b)=>{if(worker.IsBusy){b.Cancel=true;MessageBox.Show("Aguarde a conclusão da instalação.","FiveDays");}};
            UpdateLabel();
        }
        void UpdateLabel(){install.Text=Program.CanUpgrade(folder.Text)?"Atualizar e abrir":"Instalar e abrir";state.Text="Nenhum modelo será baixado durante a instalação.";}
        void BeginInstall(){
            if(worker.IsBusy)return;
            if(String.IsNullOrWhiteSpace(folder.Text)){state.Text="Escolha uma pasta.";return;}
            open.Enabled=false;folder.Enabled=browse.Enabled=install.Enabled=false;
            worker.RunWorkerAsync(folder.Text.Trim());
        }
        void OpenFiveDays(){
            try{
                if(String.IsNullOrWhiteSpace(appPath)||!File.Exists(appPath))throw new IOException("Aplicativo não localizado.");
                Process.Start(new ProcessStartInfo(appPath){WorkingDirectory=Path.GetDirectoryName(appPath),UseShellExecute=true});
                state.Text="FiveDays aberto. Escolha os modelos desejados na primeira abertura.";
            }catch(Exception e){state.Text="Instalado, mas não abriu: "+e.Message;}
        }
    }
}
