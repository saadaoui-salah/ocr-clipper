"""
importos

deflist_files(directory):
try:
files=[fforfinos.listdir(directory)ifos.path.isfile(os.path.join(directory,f))]
forfileinfiles:
print(file)
returnlen(files)
exceptExceptionase:
print(f"Error:{e}")
return0

if__name__=="__main__":
directory="."
total_files=list_files(directory)
print(f"Totalnumberoffiles:{total_files}")
"""